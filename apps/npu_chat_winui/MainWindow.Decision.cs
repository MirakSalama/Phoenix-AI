using System.Text.Json;

namespace NpuChat;

public sealed partial class MainWindow
{
    private DecisionRouter? decisionRouter;
    private long retryDecisionAfter;
    private bool decisionUnavailable => Environment.TickCount64 < retryDecisionAfter;

    private int trayGeneration;
    private bool retireDecisionRouter;

    private void RefreshDecisionResidency()
    {
        if (closing.IsCancellationRequested || !routerInstalled) return;
        bool pluggedIn = NpuPowerController.IsPluggedIn;
        if (!pluggedIn)
        {
            if (decisionRouter?.PreloadRequested == true) RetireDecisionRouter();
            return;
        }
        var rtx = gpus.FirstOrDefault(g => !g.Integrated && g.Name.Contains("RTX", StringComparison.OrdinalIgnoreCase));
        if (!DecisionRouter.ShouldPreload(workspaceUsable && workspace.UseDecisionRouter && !decisionUnavailable,
                pluggedIn, HiddenInTray, WorkScheduler.AvailableHostBytes() >> 20, rtx?.FreeMiB ?? 0)) return;
        retireDecisionRouter = false;
        decisionRouter ??= new DecisionRouter(project);
        _ = PreloadDecisionAsync(decisionRouter);
    }

    private async Task PreloadDecisionAsync(DecisionRouter router)
    {
        try { await router.PreloadAsync(closing.Token); }
        catch (Exception error) when (error is IOException or OperationCanceledException or JsonException or
                                      InvalidOperationException or System.ComponentModel.Win32Exception)
        {
            DiagnosticLog.Write("d1-router", $"Preload skipped ({error.GetType().Name}). Routing remains on demand.");
        }
    }

    private void RetireDecisionRouter()
    {
        retireDecisionRouter = decisionActive;
        if (decisionActive) return;
        decisionRouter?.Dispose();
        decisionRouter = null;
    }

    private async Task ReleaseTrayRouterAsync()
    {
        int generation = ++trayGeneration;
        int seconds = int.TryParse(Environment.GetEnvironmentVariable("PHOENIX_D1_TRAY_SECONDS"), out int value)
            ? Math.Clamp(value, 1, 3600) : 90;
        try { await Task.Delay(TimeSpan.FromSeconds(seconds), closing.Token); }
        catch (OperationCanceledException) { return; }
        if (generation == trayGeneration && HiddenInTray) RetireDecisionRouter();
    }

    private void BackOffDecisionRouter() => retryDecisionAfter = Environment.TickCount64 + 30_000;

    private async Task<ToolDecision> ChooseRouteAsync(string text, bool canSearch, Uri? address, string? localReference)
    {
        if (decisionUnavailable || !workspaceUsable || !workspace.UseDecisionRouter || text.Length > 1500 ||
            !DecisionRouter.IsInstalled(project))
            return new();
        bool hasDocuments = TurnWorkspace.Knowledge.Count > 0;
        bool hasMemory = TurnWorkspace.Memory.Count > 0;
        bool canReadPage = address is not null && VisibleTurnServers.Any(IsApprovedChrome);
        var skills = TurnWorkspace.DecisionSkills(text, SharedTurnSkills);
        if (!canSearch && !canReadPage && !hasDocuments && !hasMemory && skills.Length == 0) return new();
        if (hasDocuments && ToolRouting.NamesLocalDocument(text)) return new(DecisionRoute.Documents, FromModel: false);
        SetPhase(Phase.PreparingTools, "Choosing a source…");
        try
        {
            decisionRouter ??= new DecisionRouter(project);
            SetDecisionActivity(true);
            var decision = await decisionRouter.ChooseAsync(text, canSearch, address is not null, canReadPage,
                hasDocuments, hasMemory, skills, closing.Token, localReference);
            return workspace.UseDecisionRouter ? decision : new();
        }
        catch (Exception error) when (error is IOException or UnauthorizedAccessException or HttpRequestException or
                                      OperationCanceledException or JsonException or InvalidOperationException or
                                      KeyNotFoundException or System.ComponentModel.Win32Exception or System.Net.Sockets.SocketException)
        {
            if (workspace.UseDecisionRouter && !closing.IsCancellationRequested) BackOffDecisionRouter();
            decisionRouter?.Dispose();
            decisionRouter = null;
            DiagnosticLog.Write("d1-router", $"Using standard routing: {error.GetType().Name}");
            return new();
        }
        finally { SetDecisionActivity(false); }
    }

    private void SetDecisionRouterEnabled(bool enabled)
    {
        bool previous = workspace.UseDecisionRouter;
        workspace.UseDecisionRouter = enabled;
        if (previous != enabled && !SaveWorkspace())
        {
            workspace.UseDecisionRouter = previous;
            throw new IOException("Could not save the decision router setting.");
        }
        retryDecisionAfter = 0;
        if (enabled) RefreshDecisionResidency();
        else RetireDecisionRouter();
    }
}
