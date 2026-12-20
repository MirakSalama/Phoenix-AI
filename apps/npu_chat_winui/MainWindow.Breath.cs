using Microsoft.UI.Xaml;
using Microsoft.UI.Xaml.Automation;
using Microsoft.UI.Xaml.Controls;
using Microsoft.UI.Xaml.Media;

namespace NpuChat;

public sealed partial class MainWindow
{
    private readonly DispatcherTimer breathTimer = new() { Interval = TimeSpan.FromMilliseconds(250) };
    private ContextBreath? turnBreathPeak;
    private BreathMeter phoenixBreathMeter = null!;

    private sealed record BreathMeter(Border Track, Border Fill, ColumnDefinition Used, ColumnDefinition Available);

    private BreathMeter CreateBreathMeter(double height)
    {
        var used = new ColumnDefinition { Width = new GridLength(0) };
        var available = new ColumnDefinition();
        var fill = new Border { CornerRadius = new CornerRadius(height / 2) };
        var track = new Border
        {
            Height = height,
            CornerRadius = new CornerRadius(height / 2),
            VerticalAlignment = VerticalAlignment.Center,
            Background = (Brush)Surface.Resources["Edge"],
            Child = new Grid { ColumnDefinitions = { used, available }, Children = { fill } }
        };
        return new(track, fill, used, available);
    }

    private void BeginBreathTurn()
    {
        turnBreathPeak = null;
        foreach (var indicator in workerSlots.Append(gatekeeperLight))
        {
            indicator.LastBreath = null;
            indicator.LastBreathSource = null;
        }
        engine?.ResetBreath();
        modelEngine?.ResetBreath();
    }

    private void RememberBreath(ContextBreath? reading)
    {
        if (reading is { Estimated: false }) turnBreathPeak = ContextBreath.Tightest([turnBreathPeak, reading]);
    }

    private void RefreshPhoenixBreath()
    {
        if (!BioMonitorVisible)
        {
            breathTimer.Stop();
            return;
        }

        var active = new List<ContextBreath?>(WorkerSlotCount + 1);
        var gatekeeper = gatekeeperLight.Active ? engine?.Breath : null;
        if (gatekeeper is not null) gatekeeper = gatekeeper with { Worker = "Gatekeeper" };
        SetWorkerBreath(gatekeeperLight, gatekeeper);
        active.Add(gatekeeper);
        for (int index = 0; index < workerSlots.Count; index++)
        {
            ContextBreath? reading = workerSlotOwners[index] switch
            {
                ScheduledWorker worker => worker.Breath,
                { } owner when ReferenceEquals(owner, manualWorker) => modelEngine?.Breath,
                _ => null
            };
            if (reading is not null && reading.Worker is null)
                reading = reading with { Worker = workerSlots[index].Name.Text };
            SetWorkerBreath(workerSlots[index], reading);
            active.Add(reading);
        }

        bool working = scheduledJobs.Count > 0 || gatekeeperLight.Active || workerSlotOwners.Contains(manualWorker);
        if (working && !breathTimer.IsEnabled) breathTimer.Start();
        if (!working) breathTimer.Stop();
        var latest = ContextBreath.Tightest(active);
        var display = latest ?? turnBreathPeak;
        SetBreathBar(phoenixBreathMeter, display);
        PhoenixBreathValue.Text = display is null ? working ? "Measuring…" : "Idle" :
            $"{(latest is null ? "Last · " : "")}{display.Worker} · {BreathRemaining(display)} left";
        string details = display is null ? "Phoenix Breath shows how much room is left in the tightest worker context." :
            (latest is null ? "Tightest window in the last turn. " : "Tightest active worker window. ") + DescribeBreath(display);
        SetBreathDescription(PhoenixBreathPanel, details);
    }

    private static void SaveWorkerBreath(WorkerIndicator worker, ContextBreath? reading)
    {
        if (reading is not { Estimated: false }) return;
        string source = $"{worker.Name.Text} · {worker.Status.Text}";
        worker.LastBreath = worker.LastBreathSource == source
            ? ContextBreath.Tightest([worker.LastBreath, reading]) : reading;
        worker.LastBreathSource = source;
    }

    private void SetWorkerBreath(WorkerIndicator worker, ContextBreath? reading)
    {
        if (worker.Breath is not { } bar || worker.BreathValue is not { } value) return;
        SaveWorkerBreath(worker, reading);
        var display = worker.Active ? reading : worker.LastBreath;
        SetBreathBar(bar, display);
        bar.Fill.Opacity = worker.Active ? 1 : 0.6;
        value.Text = display is null ? "—" : worker.Active ? $"{BreathRemaining(display)} left" : $"Last · {BreathRemaining(display)}";
        string details = worker.Description;
        if (display is not null)
            details += worker.Active ? $" {DescribeBreath(display)}" : $"\nLast run · {worker.LastBreathSource}\n{DescribeBreath(display)}";
        SetBreathDescription(worker.Card, details);
    }

    private static string BreathRemaining(ContextBreath reading) => $"{(reading.Estimated ? "~" : "")}{reading.Remaining:N0}";

    private void SetBreathBar(BreathMeter bar, ContextBreath? reading)
    {
        if (Equals(bar.Track.Tag, reading)) return;
        bar.Track.Tag = reading;
        double used = reading?.Percent ?? 0;
        bar.Used.Width = new GridLength(used, GridUnitType.Star);
        bar.Available.Width = new GridLength(100 - used, GridUnitType.Star);
        bar.Fill.Background = (Brush)Surface.Resources[reading?.Level switch
        {
            BreathLevel.ReserveExceeded => "BreathRed",
            BreathLevel.NearLimit => "Ember",
            _ => "Mint"
        }];
    }

    private static string DescribeBreath(ContextBreath reading)
    {
        string status = reading.Level switch
        {
            BreathLevel.ReserveExceeded => "Safety reserve exceeded.",
            BreathLevel.NearLimit => "Near the context limit.",
            _ => "Context has room."
        };
        return $"{reading.Worker} {reading.Mode} {reading.Detail}\n" +
            $"{(reading.Estimated ? "Estimated" : "Measured")} context. {reading.Used:N0} of {reading.Capacity:N0} tokens used, " +
            (reading.Planned > 0 ? $"{reading.Planned:N0} planned, " : "") +
            $"{reading.Remaining:N0} left, {reading.Reserve:N0} reserved. {status}";
    }

    private static void SetBreathDescription(FrameworkElement element, string details)
    {
        if (Equals(ToolTipService.GetToolTip(element), details)) return;
        ToolTipService.SetToolTip(element, details);
        AutomationProperties.SetHelpText(element, details);
    }
}
