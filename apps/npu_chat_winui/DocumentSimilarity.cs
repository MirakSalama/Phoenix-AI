using System.Diagnostics;
using System.Text.Json;

namespace NpuChat;

internal static class DocumentSimilarity
{
    internal static Func<string[], float[]?>? ForProject(string project, CancellationToken cancel)
    {
        string model = Path.Combine(PortableRuntime.ModelRoot(project), "minilm-l6-v2");
        string script = Path.Combine(project, "experiments", "document_similarity.py");
        string? python = LocalEngine.LocalPython;
        if (python is null || !File.Exists(python) || !File.Exists(script) ||
            !File.Exists(Path.Combine(model, "model.onnx")) || !File.Exists(Path.Combine(model, "tokenizer.json")))
            return null;
        return texts => Score(python, script, model, texts, cancel).GetAwaiter().GetResult();
    }

    private static async Task<float[]?> Score(string python, string script, string model, string[] texts, CancellationToken cancel)
    {
        var start = new ProcessStartInfo(python)
        {
            UseShellExecute = false, CreateNoWindow = true, RedirectStandardInput = true,
            RedirectStandardOutput = true, RedirectStandardError = true
        };
        start.ArgumentList.Add(script);
        start.ArgumentList.Add(model);
        using var timeout = CancellationTokenSource.CreateLinkedTokenSource(cancel);
        timeout.CancelAfter(TimeSpan.FromSeconds(8));
        using var process = new Process { StartInfo = start };
        bool started = false;
        try
        {
            timeout.Token.ThrowIfCancellationRequested();
            started = process.Start();
            if (!started) return null;
            var output = process.StandardOutput.ReadToEndAsync(timeout.Token);
            var errors = process.StandardError.ReadToEndAsync(timeout.Token);
            await process.StandardInput.WriteAsync(JsonSerializer.Serialize(texts).AsMemory(), timeout.Token).ConfigureAwait(false);
            process.StandardInput.Close();
            await process.WaitForExitAsync(timeout.Token).ConfigureAwait(false);
            if (process.ExitCode != 0)
            {
                DiagnosticLog.Write("document-search", $"MiniLM exited {process.ExitCode}: {(await errors.ConfigureAwait(false)).Length} diagnostic characters.");
                return null;
            }
            var scores = JsonSerializer.Deserialize<float[]>(await output.ConfigureAwait(false));
            return scores?.Length == texts.Length - 1 && scores.All(float.IsFinite) ? scores : null;
        }
        catch (Exception error) when (error is IOException or System.ComponentModel.Win32Exception or JsonException
                                     or OperationCanceledException or InvalidOperationException)
        {
            DiagnosticLog.Write("document-search", $"Using keyword search: {error.GetType().Name}.");
            return null;
        }
        finally
        {
            if (started && !process.HasExited)
            {
                try { process.Kill(entireProcessTree: true); }
                catch (Exception error) when (error is InvalidOperationException or System.ComponentModel.Win32Exception) { }
            }
        }
    }
}
