using System.Diagnostics;
using System.Text.Json;

namespace NpuChat;

internal enum DecisionRoute { Default, Local, Web, Publisher, Page, Documents, Memory, Skill }

internal sealed record ToolDecision(DecisionRoute Route = DecisionRoute.Default, LocalSkill? Skill = null, bool FromModel = true);

internal sealed class DecisionRouter : IDisposable
{
    private const string Checkpoint = "d1-omni-600M-Q8_0.gguf";
    private enum TeamSize { One = 1, Two, Three, Four }
    private readonly string project;
    private readonly SharedTerminalRouter proxy = new();
    private CancellationTokenSource? sharedQueries;

    internal DecisionRouter(string project) => this.project = project;

    private static string Model(string project) => Path.Combine(PortableRuntime.ModelRoot(project), "d1-omni-600m", Checkpoint);
    private static string Server(string project) => Path.Combine(project, "cache", "llama-vulkan", "llama-server.exe");

    internal static bool IsInstalled(string project) => File.Exists(Model(project)) && File.Exists(Server(project)) && SharedTerminalRouter.Installed(project);

    private Task? preload;
    internal bool PreloadRequested => preload is not null;

    internal static bool ShouldPreload(bool enabled, bool pluggedIn, bool hidden, long availableMiB, int freeVramMiB)
        => enabled && pluggedIn && !hidden && availableMiB >= 1536 && freeVramMiB >= 768;

    internal Task PreloadAsync(CancellationToken closing)
    {
        if (preload is not null) return preload;
        sharedQueries ??= new();
        var lifetime = sharedQueries.Token;
        return preload = Task.Run(async () =>
        {
            using var deadline = CancellationTokenSource.CreateLinkedTokenSource(closing, lifetime);
            deadline.CancelAfter(TimeSpan.FromSeconds(15));
            string ack = await proxy.RunAsync(project, """{"preload":true}""", deadline.Token);
            using var result = JsonDocument.Parse(ack);
            if (!result.RootElement.TryGetProperty("accepted", out var accepted) || !accepted.GetBoolean())
                throw new InvalidOperationException("D1 preload was declined.");
        }, lifetime);
    }

    internal async Task<ToolDecision> ChooseAsync(string text, bool canSearch, bool hasPublisher, bool canReadPage,
        bool hasDocuments, bool hasMemory, IReadOnlyList<LocalSkill> skills, CancellationToken cancellation,
        string? localReference = null)
    {
        var elapsed = Stopwatch.StartNew();
        var options = new Dictionary<string, string>
        {
            ["local"] = "Answer from conversation or general knowledge. Includes drafting, editing, hypothetical questions, " +
                        "and discussing a site without asking to fetch it."
        };
        if (canSearch)
            options.Add("web", hasPublisher
                ? "Search the named publisher for matching public information, reporting, articles or updates on a topic."
                : "Find current public information, recent coverage, or independent sources by searching the web.");
        if (canReadPage)
            options.Add("page", "Open and read the provided website or URL itself, then describe or answer from that page.");
        if (hasDocuments)
            options.Add("documents", "Look up the answer in a named or implied local file, itinerary, trip plan, schedule, policy, PDF, notes or knowledge collection. The latest request may refer to a subject from the previous reply.");
        if (hasMemory)
            options.Add("memory", "Recall a personal preference or fact the user previously told Phoenix. This applies only when the latest request asks what the user previously said or preferred.");

        var byOption = new Dictionary<string, LocalSkill>(StringComparer.Ordinal);
        foreach (var skill in skills.Take(4))
        {
            string key = $"skill_{byOption.Count + 1}";
            byOption.Add(key, skill);
            options.Add(key, LocalWorkspace.Limit($"{skill.Name}. {skill.Description}", 230));
        }
        var query = new
        {
            state = localReference is null ? text :
                JsonSerializer.Serialize(new { latest_request = text, previous_reply_for_reference = localReference }),
            questions = new
            {
                route = new { type = "choice", instructions = "What does the user’s latest request ask the assistant to do?", criteria = options }
            }
        };
        using var json = await QueryAsync(query, TimeSpan.FromSeconds(8), cancellation);
        var answer = json.RootElement.GetProperty("answers").GetProperty("route");
        string? choice = answer.GetProperty("choice").GetString();
        string source = json.RootElement.TryGetProperty("source", out var origin) ? origin.GetString() ?? "d1" : "d1";
        bool fromModel = source == "d1";
        if (!fromModel && source != "rule" && !(source == "deferred-local" && choice == "local"))
            throw new JsonException("Invalid decision source.");
        double confidence = fromModel ? answer.GetProperty("confidence").GetDouble() : 0;
        string label = choice is not null && options.ContainsKey(choice) ? choice : "unknown";
        DiagnosticLog.Write("d1-router", $"Choice {label} via {source}; web eligible={canSearch}; {elapsed.ElapsedMilliseconds} ms");
        ToolDecision selected = label switch
        {
            "local" when confidence >= 0.75 || !fromModel => new(DecisionRoute.Local),
            "web" when confidence >= 0.70 || !fromModel => new(hasPublisher ? DecisionRoute.Publisher : DecisionRoute.Web),
            "page" when confidence >= 0.75 || !fromModel => new(DecisionRoute.Page),
            "documents" when confidence >= 0.78 || !fromModel => new(DecisionRoute.Documents),
            "memory" when confidence >= 0.78 || !fromModel => new(DecisionRoute.Memory),
            _ when fromModel && confidence >= 0.72 && byOption.TryGetValue(label, out var skill) => new(DecisionRoute.Skill, skill),
            _ => new()
        };
        return selected with { FromModel = fromModel };
    }

    internal async Task<(WorkIntent? Intent, ReplySize? Size, RequestReadiness? Readiness, int? Workers)> ClassifyWorkAsync(
        string text, CancellationToken cancellation)
    {
        var elapsed = Stopwatch.StartNew();
        var query = new
        {
            state = text,
            questions = new
            {
                work = new
                {
                    type = "choice", instructions = "Classify the work needed to answer this user request.",
                    criteria = new
                    {
                        quick = "Greeting, straightforward fact, tiny rewrite, or short routine answer.",
                        standard = "Ordinary explanation, summary, or creative writing with one main task.",
                        deep = "Complex technical reasoning, planning, debugging, or detailed analysis.",
                        split = "Several independent items to analyze or compare before combining the results.",
                        verify = "The user asks to audit, double-check, or independently verify a result or reasoning."
                    }
                },
                workers = new
                {
                    type = "choice", instructions = "How many independent model workers would be useful on this request, including the writer? Honor an explicit requested team size when feasible.",
                    criteria = new
                    {
                        one = "One self-contained task that one writer can finish.",
                        two = "Two separable jobs, such as a solution and an independent review.",
                        three = "Three substantial areas that can be investigated independently.",
                        four = "Four or more independent parts, alternatives, or requested roles to investigate before combining."
                    }
                },
                readiness = new
                {
                    type = "choice", instructions = "Can the assistant make useful progress on the latest request with the conversation and evidence supplied?",
                    criteria = new
                    {
                        ready = "The request is actionable. General questions, creative work and requests with a reasonable default are ready.",
                        blocked = "A specific essential input, referenced item, or destination is missing and cannot be resolved from context. A short clarifying question is necessary."
                    }
                },
                length = new
                {
                    type = "choice", instructions = "Estimate the length of the final answer the user wants. Judge answer length separately from difficulty.",
                    criteria = new
                    {
                        brief = "One or two sentences, a short fact, or a quick reply.",
                        normal = "A few paragraphs, a short list, or an ordinary explanation.",
                        detailed = "A substantial explanation, step-by-step instructions, or several sections.",
                        extended = "A long article, full draft, extensive code, or a comprehensive report."
                    }
                }
            }
        };
        using var json = await QueryAsync(query, TimeSpan.FromSeconds(10), cancellation);
        var answers = json.RootElement.GetProperty("answers");
        var team = ConfidentChoice<TeamSize>(answers, "workers");
        DiagnosticLog.Write("d1-router", $"Work classification completed in {elapsed.ElapsedMilliseconds} ms; team size={team?.ToString() ?? "uncertain"}");
        return (ConfidentChoice<WorkIntent>(answers, "work"), ConfidentChoice<ReplySize>(answers, "length"),
            ConfidentChoice<RequestReadiness>(answers, "readiness", 0.75), team.HasValue ? (int)team.Value : null);
    }

    private static T? ConfidentChoice<T>(JsonElement answers, string key, double threshold = 0.65) where T : struct, Enum =>
        answers.TryGetProperty(key, out var answer) && answer.ValueKind == JsonValueKind.Object &&
        answer.TryGetProperty("confidence", out var confidence) && confidence.ValueKind == JsonValueKind.Number &&
        confidence.TryGetDouble(out double score) && score >= threshold &&
        answer.TryGetProperty("choice", out var choice) && choice.ValueKind == JsonValueKind.String &&
        Enum.TryParse<T>(choice.GetString(), true, out var value) && Enum.IsDefined(value) ? value : null;

    private async Task<JsonDocument> QueryAsync<T>(T query, TimeSpan queryLimit, CancellationToken cancellation)
    {
        sharedQueries ??= new();
        using var deadline = CancellationTokenSource.CreateLinkedTokenSource(cancellation, sharedQueries.Token);
        deadline.CancelAfter(TimeSpan.FromSeconds(15) + queryLimit);
        string response = await proxy.RunAsync(project, JsonSerializer.Serialize(query), deadline.Token);
        return JsonDocument.Parse(response);
    }

    internal async Task StopForMemoryAsync()
    {
        if (sharedQueries is null) return;
        Dispose();
        using var limit = new CancellationTokenSource(TimeSpan.FromSeconds(2));
        using var release = new SharedTerminalRouter();
        try { await release.RunAsync(project, null, limit.Token); }
        catch (Exception error) when (error is IOException or OperationCanceledException or
                                      InvalidOperationException or System.ComponentModel.Win32Exception)
        { DiagnosticLog.Write("memory", $"Shared D1 release unavailable: {error.GetType().Name}."); }
    }

    public void Dispose()
    {
        sharedQueries?.Cancel();
        sharedQueries?.Dispose();
        sharedQueries = null;
        proxy.Dispose();
    }
}
