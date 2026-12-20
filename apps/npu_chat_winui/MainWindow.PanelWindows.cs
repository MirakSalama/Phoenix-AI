using System.Runtime.InteropServices;
using Microsoft.UI.Windowing;
using Microsoft.UI.Xaml;
using Microsoft.UI.Xaml.Controls;
using Microsoft.UI.Xaml.Media;
using Windows.Graphics;
using WinRT.Interop;

namespace NpuChat;

public sealed partial class MainWindow
{
    private readonly Dictionary<string, Window> panelWindows = new(StringComparer.Ordinal);
    private Window? focusedPanel;

    [DllImport("user32.dll", EntryPoint = "SetWindowLongPtrW")]
    private static extern nint SetPanelOwner(nint window, int index, nint owner);

    private bool ActivatePanel(string title)
    {
        if (!panelWindows.TryGetValue(title, out var window)) return false;
        window.AppWindow.Show();
        if (window.AppWindow.Presenter is OverlappedPresenter { State: OverlappedPresenterState.Minimized } presenter)
            presenter.Restore();
        window.Activate();
        return true;
    }

    private async Task<ContentDialogResult> ShowWorkspaceAsync(ContentDialog dialog)
    {
        string title = dialog.Title?.ToString() ?? "Phoenix AI";
        if (ActivatePanel(title)) return ContentDialogResult.None;
        if (closing.IsCancellationRequested) return ContentDialogResult.None;
        double preferredWidth = dialog.Resources.TryGetValue("ContentDialogMaxWidth", out var width) && width is double w ? w : 560;
        double preferredHeight = dialog.Resources.TryGetValue("ContentDialogMaxHeight", out var height) && height is double h ? h : 560;
        var window = new Window { Title = $"{title} · Phoenix AI", ExtendsContentIntoTitleBar = true };
        var titleText = new TextBlock
        {
            Text = title, FontSize = 13, FontWeight = Microsoft.UI.Text.FontWeights.SemiBold,
            TextTrimming = TextTrimming.CharacterEllipsis, VerticalAlignment = VerticalAlignment.Center,
            Foreground = (Brush)Surface.Resources["HeaderText"], Margin = new Thickness(14, 0, 140, 0)
        };
        var header = new Grid { Height = 36, Background = (Brush)Surface.Resources["HeaderFill"], Children = { titleText } };
        var root = new Grid
        {
            RequestedTheme = Surface.RequestedTheme, Background = (Brush)Surface.Resources["Panel"],
            RowDefinitions = { new RowDefinition { Height = GridLength.Auto }, new RowDefinition() },
            Children = { header }
        };
        dialog.Title = null;
        dialog.XamlRoot = null;
        dialog.RequestedTheme = ElementTheme.Default;
        dialog.FullSizeDesired = true;
        dialog.BorderThickness = new Thickness(0);
        dialog.CornerRadius = new CornerRadius(0);
        dialog.Margin = new Thickness(0);
        root.Children.Add(dialog);
        dialog.HorizontalAlignment = HorizontalAlignment.Stretch;
        dialog.VerticalAlignment = VerticalAlignment.Stretch;
        dialog.HorizontalContentAlignment = HorizontalAlignment.Stretch;
        dialog.VerticalContentAlignment = VerticalAlignment.Stretch;
        dialog.Resources["ContentDialogMinWidth"] = 0d;
        dialog.Resources["ContentDialogMinHeight"] = 0d;
        dialog.Resources["ContentDialogCornerRadius"] = new CornerRadius(0);
        dialog.Resources["ContentDialogTitleMargin"] = new Thickness(0);
        Grid.SetRow(dialog, 1);
        window.Content = root;
        root.Resources["ControlCornerRadius"] = new CornerRadius(shownTheme == "retro" ? 0 : shownTheme == "minimalist" ? 2 : 5);
        window.SetTitleBar(header);
        StyleWindowTitleBar(window.AppWindow);
        string icon = Path.Combine(AppContext.BaseDirectory, "Assets", "Phoenix.ico");
        if (File.Exists(icon)) window.AppWindow.SetIcon(icon);
        SetPanelOwner(WindowNative.GetWindowHandle(window), -8, WindowNative.GetWindowHandle(this));
        var work = DisplayArea.GetFromWindowId(AppWindow.Id, DisplayAreaFallback.Primary).WorkArea;
        int pixelsWidth = Math.Min((int)work.Width, ScaleForDpi((int)Math.Clamp(preferredWidth + 24, 380, 1000)));
        int minimumHeight = title == "Phoenix Bio Mon" ? 180 : 320;
        int pixelsHeight = Math.Min((int)work.Height, ScaleForDpi((int)Math.Clamp(preferredHeight + 52, minimumHeight, 850)));
        int left = Math.Clamp(AppWindow.Position.X + (AppWindow.Size.Width - pixelsWidth) / 2, work.X, work.X + work.Width - pixelsWidth);
        int top = Math.Clamp(AppWindow.Position.Y + (AppWindow.Size.Height - pixelsHeight) / 2, work.Y, work.Y + work.Height - pixelsHeight);
        window.AppWindow.MoveAndResize(new RectInt32(left, top, pixelsWidth, pixelsHeight));
        var done = new TaskCompletionSource<ContentDialogResult>(TaskCreationOptions.RunContinuationsAsynchronously);
        bool finishing = false;
        window.AppWindow.Closing += (_, args) =>
        {
            if (finishing || closing.IsCancellationRequested) return;
            args.Cancel = true;
            dialog.Hide(); // Retains existing close validation, including benchmark cancellation.
        };
        window.Closed += (_, _) =>
        {
            if (ReferenceEquals(focusedPanel, window)) focusedPanel = null;
            panelWindows.Remove(title);
            done.TrySetResult(ContentDialogResult.None);
            UpdateAmbientMotion();
        };
        window.Activated += (_, state) =>
        {
            if (state.WindowActivationState != WindowActivationState.Deactivated) focusedPanel = window;
            else if (ReferenceEquals(focusedPanel, window)) focusedPanel = null;
            UpdateAmbientMotion();
        };
        root.SizeChanged += (_, args) =>
        {
            dialog.Resources["ContentDialogMaxWidth"] = Math.Max(1, args.NewSize.Width);
            dialog.Resources["ContentDialogMaxHeight"] = Math.Max(1, args.NewSize.Height - header.Height);
            StretchPanelFrame(dialog, args.NewSize.Width, args.NewSize.Height - header.Height);
        };
        dialog.Loaded += (_, _) => StretchPanelFrame(dialog, root.ActualWidth, root.ActualHeight - header.Height);
        root.Loaded += async (_, _) =>
        {
            if (done.Task.IsCompleted || closing.IsCancellationRequested) return;
            try
            {
                dialog.XamlRoot = root.XamlRoot;
                var operation = dialog.ShowAsync(ContentDialogPlacement.InPlace);
                StretchPanelFrame(dialog, root.ActualWidth, root.ActualHeight - header.Height);
                var result = await operation;
                finishing = true;
                done.TrySetResult(result);
                window.Close();
            }
            catch (Exception error)
            {
                DiagnosticLog.Write("app", $"Panel {title}: {error.GetType().Name}");
                finishing = true;
                done.TrySetException(error);
                window.Close();
            }
        };
        panelWindows.Add(title, window);
        using var cancel = closing.Token.Register(() => DispatcherQueue.TryEnqueue(() =>
        {
            if (done.Task.IsCompleted) return;
            finishing = true;
            dialog.Hide();
            window.Close();
            done.TrySetResult(ContentDialogResult.None);
        }));
        window.Activate();
        return await done.Task;
    }

    private static void StretchPanelFrame(DependencyObject element, double width, double height)
    {
        if (element is Border { Name: "BackgroundElement" } frame)
        {
            frame.HorizontalAlignment = HorizontalAlignment.Stretch;
            frame.VerticalAlignment = VerticalAlignment.Stretch;
            frame.Width = frame.MaxWidth = Math.Max(1, width);
            frame.Height = frame.MaxHeight = Math.Max(1, height);
            frame.CornerRadius = new CornerRadius(0);
            frame.BorderThickness = new Thickness(0);
            frame.Margin = new Thickness(0);
            return;
        }
        for (int index = 0; index < VisualTreeHelper.GetChildrenCount(element); index++)
            StretchPanelFrame(VisualTreeHelper.GetChild(element, index), width, height);
    }
}
