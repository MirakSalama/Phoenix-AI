using Microsoft.UI.Xaml;
using Microsoft.UI.Xaml.Controls;

namespace NpuChat;

public sealed partial class MainWindow
{
    private ContentDialog? bioMonitorDialog;

    private bool BioMonitorVisible => bioMonitorDialog is not null && !closing.IsCancellationRequested && !HiddenInTray;

    private void BioMonitorToggle_Unchecked(object sender, RoutedEventArgs args) => bioMonitorDialog?.Hide();

    private async void BioMonitorToggle_Checked(object sender, RoutedEventArgs args)
    {
        if (bioMonitorDialog is not null || closing.IsCancellationRequested || HiddenInTray) return;
        var scroll = new ScrollViewer
        {
            Content = BioMonitorPanel,
            HorizontalScrollBarVisibility = ScrollBarVisibility.Disabled,
            VerticalScrollBarVisibility = ScrollBarVisibility.Auto
        };
        var dialog = WorkspaceDialog("Phoenix Bio Mon", scroll);
        scroll.SizeChanged += (_, size) => LayoutBioMonitor(size.NewSize.Width, size.NewSize.Height);
        dialog.CloseButtonText = "";
        dialog.Resources["ContentDialogMaxWidth"] = 1000d;
        dialog.Resources["ContentDialogMaxHeight"] = 220d;
        bioMonitorDialog = dialog;
        SetActionName(BioMonitorToggle, "Close Phoenix Bio Mon");
        monitorTimer.Start();
        dialog.Opened += async (_, _) =>
        {
            if (BioMonitorToggle.IsChecked != true) dialog.Hide();
            else await RefreshDeviceGaugesAsync();
        };
        try
        {
            UpdateWorkerPanel();
            await ShowWorkspaceAsync(dialog);
        }
        catch (Exception error)
        {
            DiagnosticLog.Write("hardware", $"BioMon window: {error.GetType().Name}");
            if (!closing.IsCancellationRequested) FullStatus.Text = "Couldn’t open Phoenix Bio Mon.";
        }
        finally
        {
            bioMonitorDialog = null;
            monitorTimer.Stop();
            scroll.Content = null;
            dialog.Content = null;
            if (!closing.IsCancellationRequested)
            {
                BioMonitorToggle.IsChecked = false;
                SetActionName(BioMonitorToggle, "Open Phoenix Bio Mon");
                UpdateWorkerPanel();
            }
        }
    }

    private void LayoutBioMonitor(double width, double height)
    {
        bool sideBySide = width >= 660 && width >= height;
        BioMonitorGaugeColumn.Width = sideBySide ? new GridLength(272) : new GridLength(1, GridUnitType.Star);
        BioMonitorBrainColumn.Width = sideBySide ? new GridLength(1, GridUnitType.Star) : new GridLength(0);
        Grid.SetColumn(BrainMonitor, sideBySide ? 1 : 0);
        Grid.SetRow(BrainMonitor, sideBySide ? 0 : 1);
        BrainMonitor.BorderThickness = sideBySide ? new Thickness(1, 0, 0, 0) : new Thickness(0, 1, 0, 0);
        BrainMonitor.Padding = sideBySide ? new Thickness(12, 0, 0, 0) : new Thickness(0, 6, 0, 0);
    }
}
