using System.Diagnostics;
using System.Text;

namespace NpuChat;

internal sealed class SharedTerminalRouter : IDisposable
{
    private static string Python(string project) => Path.Combine(project, "runtime", "python", "python.exe");
    private static string Proxy(string project) => Path.Combine(project, "apps", "phoenix_terminal", "desktop_d1.py");
    internal static bool Installed(string project) => File.Exists(Python(project)) && File.Exists(Proxy(project));

    private readonly SemaphoreSlim gate = new(1, 1);
    private Process? proxy;
    private volatile bool disposed;

    private static Process Start(string project, bool release, CancellationToken token)
    {
        token.ThrowIfCancellationRequested();
        var start = new ProcessStartInfo(Python(project))
        {
            WorkingDirectory = project, UseShellExecute = false, CreateNoWindow = true,
            RedirectStandardInput = true, RedirectStandardOutput = true, RedirectStandardError = true,
            StandardInputEncoding = new UTF8Encoding(false), StandardOutputEncoding = Encoding.UTF8,
            StandardErrorEncoding = Encoding.UTF8
        };
        foreach (string arg in new[] { "-E", "-s", "-B", "-X", "utf8", Proxy(project) })
            start.ArgumentList.Add(arg);
        start.ArgumentList.Add(release ? "--release" : "--pipe");
        var process = Process.Start(start) ?? throw new InvalidOperationException("Could not start the D1 proxy.");
        process.BeginErrorReadLine();
        return process;
    }

    internal async Task<string> RunAsync(string project, string? query, CancellationToken token)
    {
        await gate.WaitAsync(token);
        try
        {
            ObjectDisposedException.ThrowIf(disposed, this);
            if (proxy is null || proxy.HasExited)
            {
                proxy?.Dispose();
                proxy = Start(project, query is null, token);
            }
            if (query is null)
            {
                await proxy.WaitForExitAsync(token);
                return "";
            }
            await proxy.StandardInput.WriteLineAsync(query.AsMemory(), token);
            return await proxy.StandardOutput.ReadLineAsync(token)
                ?? throw new InvalidOperationException("The shared D1 proxy disconnected.");
        }
        catch
        {
            // Discard an interrupted reply so it cannot reach the next request.
            Stop();
            throw;
        }
        finally
        {
            gate.Release();
            if (disposed) Dispose();
        }
    }

    private void Stop()
    {
        using var process = proxy;
        proxy = null;
        try { if (process is { HasExited: false }) process.Kill(); }
        catch (Exception error) when (error is InvalidOperationException or System.ComponentModel.Win32Exception) { }
    }

    public void Dispose()
    {
        disposed = true;
        if (!gate.Wait(0)) return; // The active query will clean up on exit.
        try { Stop(); }
        finally { gate.Release(); }
    }
}
