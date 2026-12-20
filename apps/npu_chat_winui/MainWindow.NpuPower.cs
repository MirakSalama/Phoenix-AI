using Microsoft.UI.Xaml;
using Microsoft.UI.Xaml.Controls;

namespace NpuChat;

public sealed partial class MainWindow
{
    private readonly NpuPowerController npuPower = new();
    private bool bridgePowerBoost;

    private (StackPanel View, Func<Task> Save) NpuPowerSettings()
    {
        var modes = new PhoenixPicker
        {
            Header = "NPU power mode",
            ItemsSource = new[] { "System setting", "Auto · Boost when needed", "Power saver", "Balanced", "Performance" },
            SelectedIndex = (int)workspace.NpuPower,
            HorizontalAlignment = HorizontalAlignment.Stretch,
            IsEnabled = npuAvailable && NpuPowerController.IsAvailable && workspaceUsable &&
                phase is Phase.Ready or Phase.Failed && activeLanProfile is null && currentReply is null
        };
        var panel = new StackPanel { Spacing = 5 };
        panel.Children.Add(modes);
        panel.Children.Add(new TextBlock
        {
            Text = npuAvailable && NpuPowerController.IsAvailable
                ? "Auto temporarily boosts heavier NPU turns while plugged in. This setting applies to the Phoenix PC, including LAN chats."
                : "NPU power controls are unavailable on this PC.",
            TextWrapping = TextWrapping.Wrap,
            FontSize = 12
        });
        var check = new Button { Content = "Test NPU" };
        var result = new TextBlock { TextWrapping = TextWrapping.Wrap, FontSize = 12 };
        check.Click += async (_, _) =>
        {
            if (phase is not (Phase.Ready or Phase.Failed) || activeLanProfile is not null || currentReply is not null)
            {
                result.Text = "Wait for the current turn to finish.";
                return;
            }
            bool portable = File.Exists(Path.Combine(project, "phoenix-portable.release"));
            if (portable && !File.Exists(Path.Combine(Environment.SystemDirectory, "xrt_coreutil.dll")))
            {
                result.Text = "AMD’s XRT driver is missing. Phoenix will use another available device.";
                return;
            }
            if (!LocalEngine.HasNpuRuntime || !File.Exists(LocalEngine.WeightPath(project, LocalModel.Lfm230, LocalBackend.Npu)))
            {
                result.Text = !LocalEngine.HasNpuRuntime ? "The NPU runtime or compiled programs are missing."
                    : "Install the LFM2.5 230M NPU model in Models, then try again.";
                return;
            }
            check.IsEnabled = false;
            try
            {
                await PauseWorkersForBenchmarkAsync();
                var test = await ModelBenchmark.RunAsync(project,
                    new(LocalModel.Lfm230, "LFM2.5 230M", "NPU", null, false, true),
                    stage => result.Text = stage, closing.Token, quickNpuCheck: true);
                result.Text = test.Error is null
                    ? $"Passed on {test.Device} · first token {test.FirstTokenMs:F0} ms."
                    : $"NPU test failed. {test.Error}";
            }
            catch (OperationCanceledException) when (closing.IsCancellationRequested) { }
            catch (Exception error)
            {
                DiagnosticLog.Write("npu-test", error.ToString());
                result.Text = "The NPU test could not finish. See the diagnostic log.";
            }
            finally
            {
                if (!closing.IsCancellationRequested)
                {
                    check.IsEnabled = true;
                    SetPhase(Phase.Starting, "Restoring chat after NPU test…");
                    StartBridge(voiceOnly: !LocalEngine.HasNpuRuntime);
                }
            }
        };
        panel.Children.Add(check);
        panel.Children.Add(result);
        return (panel, async () =>
        {
            if (!modes.IsEnabled || activeLanProfile is not null || currentReply is not null ||
                phase is not (Phase.Ready or Phase.Failed) ||
                modes.SelectedIndex < 0 || (NpuPowerPolicy)modes.SelectedIndex == workspace.NpuPower) return;
            var previous = workspace.NpuPower;
            var selected = (NpuPowerPolicy)modes.SelectedIndex;
            if (!await npuPower.ApplyAsync(NpuPowerController.ManualMode(selected)))
            {
                await npuPower.ApplyAsync(NpuPowerController.ManualMode(previous));
                throw new InvalidOperationException("AMD could not change the NPU power mode. Check diagnostic logs.");
            }
            workspace.NpuPower = selected;
            if (SaveWorkspace()) return;
            workspace.NpuPower = previous;
            await npuPower.ApplyAsync(NpuPowerController.ManualMode(previous));
            throw new IOException("Could not save the NPU power mode.");
        });
    }

    private bool ShouldBoostNpu(WorkIntent intent, int promptTokens, int outputTokens, bool thinking) =>
        modelEngine?.UsesCore != true &&
        workspace.NpuPower == NpuPowerPolicy.Auto && NpuPowerController.IsAvailable && NpuPowerController.IsPluggedIn &&
        WorkScheduler.NeedsNpuBoost(intent, promptTokens, outputTokens, thinking);

    private async Task StartNpuBoostAsync()
    {
        if (await npuPower.ApplyAsync("performance") && !closing.IsCancellationRequested)
            Record(new("NPU power", "Performance", "Auto selected Performance for this turn."));
    }
}
