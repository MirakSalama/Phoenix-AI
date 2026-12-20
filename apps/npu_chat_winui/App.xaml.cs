using System.Diagnostics;
using Microsoft.UI.Xaml;
using Microsoft.Win32.SafeHandles;

namespace NpuChat;

public sealed partial class App : Application
{
    // Windows closes this handle at process exit, including an abrupt exit.
    private static readonly SafeFileHandle? WorkerJob;
    private MainWindow? window;

    static App()
    {
        DiagnosticLog.Start();
        // A terminal may still need the shared host after the last desktop window closes.
        // Start it before binding the desktop and its private workers to the lifetime job.
        string project = AppContext.BaseDirectory;
        string python = Path.Combine(project, "runtime", "python", "python.exe");
        string host = Path.Combine(project, "apps", "phoenix_terminal", "host.py");
        if (File.Exists(Path.Combine(project, "phoenix-compact.release")) && File.Exists(host) && File.Exists(python))
        {
            try
            {
                var start = new ProcessStartInfo(python)
                {
                    WorkingDirectory = project, UseShellExecute = false, CreateNoWindow = true
                };
                foreach (var arg in new[] { "-E", "-s", "-B", "-X", "utf8", host, "--on-demand" })
                    start.ArgumentList.Add(arg);
                // The host acquires its per-user, per-install lock before loading any models.
                using var process = Process.Start(start);
                if (process is not null)
                    Environment.SetEnvironmentVariable("PHOENIX_DESKTOP_CLIENT", "1");
            }
            catch (Exception error) when (error is IOException or UnauthorizedAccessException or
                                          InvalidOperationException or System.ComponentModel.Win32Exception)
            { DiagnosticLog.Write("host", $"On-demand startup unavailable: {error.Message}"); }
        }
        WorkerJob = WorkerLifetime.BindToApp();
    }

    public App()
    {
        DiagnosticLog.Write("app", $"Starting PID {Environment.ProcessId}; OS {Environment.OSVersion.Version}; " +
            $".NET {Environment.Version}; worker job attached: {WorkerJob is not null}; binary {AppContext.BaseDirectory}");
        UnhandledException += (_, args) => DiagnosticLog.Write("winui exception", args.Exception.ToString());
        AppDomain.CurrentDomain.UnhandledException += (_, args) =>
            DiagnosticLog.Write("unhandled exception", args.ExceptionObject is Exception error ? error.ToString() : "Unknown exception");
        TaskScheduler.UnobservedTaskException += (_, args) => DiagnosticLog.Write("task exception", args.Exception.ToString());
        AppDomain.CurrentDomain.ProcessExit += (_, _) => DiagnosticLog.Write("app", "Process exiting");
        InitializeComponent();
    }

    protected override void OnLaunched(LaunchActivatedEventArgs args)
    {
        window = new MainWindow();
        window.Activate();
        GC.KeepAlive(WorkerJob);
    }
}
