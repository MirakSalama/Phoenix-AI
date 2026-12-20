using System.Diagnostics;
using System.Text.Json;

namespace NpuChat;

public sealed partial class MainWindow
{
    private enum GatekeeperWork { Greeting, Quick, Acknowledgment }
    private sealed record GatekeeperRequest(int Id, PendingReply Owner, GatekeeperWork Work, LocalEngine Engine)
    {
        internal TaskCompletionSource<JsonElement?> Result { get; } = new(TaskCreationOptions.RunContinuationsAsynchronously);
    }

    private GatekeeperRequest? gatekeeperRequest;
    // Positive IDs belong to the foreground inference and voice state machine; -1 is used for voice cleanup.
    private int auxiliaryRequestId = -1;
    private bool UseFastIngress => SelectedWorkMode is (WorkMode.Smart or WorkMode.Parallel) &&
        PreferredBackend == LocalBackend.Auto;
    private const string RequestReceipt = "I’ve received your request.";

    private async Task AnswerGreetingAsync(string original, string prompt)
    {
        var owner = currentReply;
        secondaryTurn = false;
        InferenceMessage[] messages = [
            new("system", PhoenixPersonality.Prompt(workspace.Personality) +
                " Reply to this social opening in one short sentence. Your name is Phoenix."),
            new("user", prompt)
        ];
        if (await AnswerWithGatekeeperAsync(GatekeeperWork.Greeting, messages, 48, closing.Token)) return;
        if (closing.IsCancellationRequested || currentReply != owner) return;
        Stats.Text = "Phoenix · Built-in greeting";
        Record(new("Greeting", "Built-in reply", "The NPU greeting was unavailable."));
        FinishReply(PhoenixPersonality.Greeting(original, workspace.Personality) ??
            (prompt.TrimStart().StartsWith("thank", StringComparison.OrdinalIgnoreCase) ? "You’re welcome!" : "Hello! How can I help?"));
    }

    private Task<bool> TryGatekeeperQuickReplyAsync(InferenceMessage[] messages, CancellationToken cancel) =>
        AnswerWithGatekeeperAsync(GatekeeperWork.Quick, messages, 192, cancel);

    private async Task<bool> AnswerWithGatekeeperAsync(GatekeeperWork work, InferenceMessage[] messages, int limit,
        CancellationToken cancel)
    {
        if (WorkScheduler.RequiredContext(WorkScheduler.EstimateTokens(messages), limit) > capacity) return false;
        var owner = currentReply;
        var response = await RequestGatekeeperAsync(work, messages, limit, cancel);
        if (closing.IsCancellationRequested || currentReply != owner) return true;
        cancel.ThrowIfCancellationRequested();
        if (response is not { } result || string.IsNullOrWhiteSpace(result.GetProperty("response").GetString())) return false;
        string name = ModelName(LocalModel.Lfm230);
        RecordContext(result, capacity, LocalModel.Lfm230, "NPU", thinking: false);
        Record(new("Gatekeeper", work == GatekeeperWork.Greeting ? "Greeting" : "Quick reply", name + " · NPU"));
        Stats.Text = name + " · NPU · " + (work == GatekeeperWork.Greeting ? "Greeting" : "Quick reply");
        SetReplySource(voiceEnabled ? "PHOENIX" : "LOCAL NPU");
        string answer = result.GetProperty("response").GetString()!;
        if (work == GatekeeperWork.Quick)
        {
            scheduledTurn = null;
            FinishLocalReply(answer, ReplyCutoff(result));
        }
        else FinishReply(answer, cutoff: ReplyCutoff(result));
        return true;
    }

    private void StartGatekeeperAcknowledgment(string text)
    {
        if (!UseFastIngress || currentReply is not { } owner) return;
        SetReplyText(RequestReceipt);
        SetPhase(Phase.PreparingTools, "Preparing reply…");
        _ = AcknowledgeAsync(owner, text);
    }

    private async Task AcknowledgeAsync(PendingReply owner, string text)
    {
        // Both receipts are true as soon as the turn is accepted. Never present an unverified progress claim.
        InferenceMessage[] messages = [
            new("system", "Choose a receipt for the quoted request. A = I've received your request. " +
                "B = I'll work through that. Prefer B for a multi-part task. Output just A or B."),
            new("user", JsonSerializer.Serialize(LocalWorkspace.Limit(text, 480)))
        ];
        var response = await RequestGatekeeperAsync(GatekeeperWork.Acknowledgment, messages, 4, closing.Token);
        if (closing.IsCancellationRequested || currentReply != owner || owner.Text != RequestReceipt ||
            gatekeeperRequest is { Work: not GatekeeperWork.Acknowledgment }) return;
        string? choice = response?.GetProperty("response").GetString()?.Trim().TrimEnd('.');
        string receipt = string.Equals(choice, "B", StringComparison.OrdinalIgnoreCase) ? "I’ll work through that." : RequestReceipt;
        SetReplyText(receipt);
        AnnounceWork(receipt);
    }

    private async Task<JsonElement?> RequestGatekeeperAsync(GatekeeperWork work, InferenceMessage[] messages,
        int limit, CancellationToken cancel)
    {
        if (closing.IsCancellationRequested || cancel.IsCancellationRequested || !npuAvailable || engine is not { } bridge ||
            currentReply is not { } owner || lookupNarration is not null) return null;
        if (gatekeeperRequest is { Work: GatekeeperWork.Acknowledgment } && work != GatekeeperWork.Acknowledgment)
            EndGatekeeperRequest();
        if (gatekeeperRequest is not null) return null;
        var job = new GatekeeperRequest(--auxiliaryRequestId, owner, work, bridge);
        gatekeeperRequest = job;
        var elapsed = Stopwatch.StartNew();
        try
        {
            if (work != GatekeeperWork.Acknowledgment)
            {
                localStream.Clear();
                lastStreamUpdate = 0;
                SetPhase(Phase.Thinking, "Replying on the NPU…");
            }
            UpdateWorkerPanel();
            DiagnosticLog.Write("gatekeeper", $"{work} started · {ModelName(LocalModel.Lfm230)} · NPU · id={job.Id}");
            bridge.Send(new { kind = "chat", id = job.Id, gatekeeper = true, messages, max_tokens = limit });
            var response = await job.Result.Task.WaitAsync(TimeSpan.FromSeconds(work == GatekeeperWork.Quick ? 30 : 12), cancel);
            if (response is not null)
                DiagnosticLog.Write("gatekeeper", $"{work} completed · {ModelName(LocalModel.Lfm230)} · NPU · id={job.Id} · {elapsed.ElapsedMilliseconds} ms");
            return response;
        }
        catch (OperationCanceledException) when (cancel.IsCancellationRequested) { return null; }
        catch (Exception error) when (error is IOException or InvalidOperationException or TimeoutException)
        {
            DiagnosticLog.Write("gatekeeper", $"{work} unavailable · {error.GetType().Name}");
            return null;
        }
        finally
        {
            if (gatekeeperRequest == job) EndGatekeeperRequest();
        }
    }

    private bool HandleGatekeeperMessage(int id, string kind, JsonElement message)
    {
        if (gatekeeperRequest is not { } job || job.Id != id) return false;
        if (kind == "reply")
        {
            var peak = job.Engine.MeasuredPeak;
            RememberBreath(peak);
            SaveWorkerBreath(gatekeeperLight, peak);
            job.Result.TrySetResult(message);
        }
        else if (kind == "error") job.Result.TrySetResult(null);
        else if (kind == "chunk" && job.Work != GatekeeperWork.Acknowledgment && currentReply == job.Owner)
            AppendLocalChunk(message);
        return true;
    }

    private void EndGatekeeperRequest()
    {
        if (gatekeeperRequest is not { } job) return;
        gatekeeperRequest = null;
        if (job.Result.TrySetResult(null) && engine == job.Engine)
        {
            try { job.Engine.Send(new { kind = "cancel_request", id = job.Id }); }
            catch (Exception error) when (error is IOException or InvalidOperationException)
            { DiagnosticLog.Write("gatekeeper", $"Request cancellation unavailable · {error.GetType().Name}"); }
        }
        UpdateWorkerPanel();
    }
}
