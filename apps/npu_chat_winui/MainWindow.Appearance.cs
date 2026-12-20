using System.Runtime.InteropServices.WindowsRuntime;
using Microsoft.UI.Windowing;
using Microsoft.UI.Xaml;
using Microsoft.UI.Xaml.Controls;
using Microsoft.UI.Xaml.Media;
using Microsoft.UI.Xaml.Media.Animation;
using Microsoft.UI.Xaml.Media.Imaging;
using Microsoft.UI.Xaml.Shapes;
using Windows.Foundation;
using Windows.UI.ViewManagement;

namespace NpuChat;

public sealed partial class MainWindow
{
    private readonly UISettings appearanceSystem = new();
    private readonly Storyboard ambientMotion = new();
    private readonly Dictionary<SolidColorBrush, string> appearanceBrushes = [];
    private string shownTheme = "dark", shownEffect = "aurora";
    private bool shownMotion = true;
    private double shownStrength = 0.75;
    private Ellipse? pointerGlow;
    private bool AppearanceActive => !inactive || focusedPanel is not null;

    private void InitializeAppearance()
    {
        CaptureAppearanceBrushes(Application.Current.Resources);
        if (Application.Current.Resources.ThemeDictionaries["Default"] is ResourceDictionary defaults)
            CaptureAppearanceBrushes(defaults);
        ApplyAppearance(workspace.AppearanceTheme, workspace.BackgroundEffect, workspace.AppearanceMotion, workspace.BackgroundStrength);
        Surface.PointerMoved += (_, args) =>
        {
            if (graphicsReady)
            {
                var webPoint = args.GetCurrentPoint(Surface).Position;
                ForwardGraphicsPointer(webPoint.X, webPoint.Y);
                return;
            }
            if (pointerGlow is null || !shownMotion || !appearanceSystem.AnimationsEnabled || !AppearanceActive) return;
            var point = args.GetCurrentPoint(AmbientCanvas).Position;
            Canvas.SetLeft(pointerGlow, point.X - 110);
            Canvas.SetTop(pointerGlow, point.Y - 110);
        };
        Surface.PointerExited += (_, _) => { if (pointerGlow is not null) pointerGlow.Opacity = 0; };
        Surface.PointerEntered += (_, _) => { if (pointerGlow is not null) pointerGlow.Opacity = 0.6; };
        appearanceSystem.AnimationsEnabledChanged += AppearanceAnimationsChanged;
        Closed += (_, _) =>
        {
            ambientMotion.Stop();
            CloseGraphicsRenderer();
            appearanceSystem.AnimationsEnabledChanged -= AppearanceAnimationsChanged;
        };
    }

    private void AppearanceAnimationsChanged(UISettings sender, object args) =>
        DispatcherQueue.TryEnqueue(UpdateAmbientMotion);

    private void CaptureAppearanceBrushes(ResourceDictionary resources)
    {
        foreach (var entry in resources)
        {
            if (entry.Value is not SolidColorBrush brush) continue;
            string? role = $"{brush.Color.R:X2}{brush.Color.G:X2}{brush.Color.B:X2}" switch
            {
                "222D3D" => "panel", "1B2535" => "inset", "121B28" or "303A4C" => "line",
                "272F42" or "202938" => "control", "303C4F" or "354256" or "303B4D" => "hover",
                "F4F5F8" => "text", "9EABBD" => "muted", _ => null
            };
            if (role is not null) appearanceBrushes.TryAdd(brush, role);
        }
    }

    private void ApplyAppearance(string? theme, string? effect, bool motion, double strength)
    {
        shownTheme = theme is not null && PhoenixAppearance.Themes.ContainsKey(theme) ? theme : "dark";
        shownEffect = PhoenixAppearance.Effects.Any(item => item.Id == effect) ? effect! : "aurora";
        shownMotion = motion;
        shownStrength = double.IsFinite(strength) ? Math.Clamp(strength, 0.15, 1) : 0.75;
        var p = PhoenixAppearance.Themes[shownTheme];
        Surface.RequestedTheme = p.Light ? ElementTheme.Light : ElementTheme.Dark;
        Surface.Background = new SolidColorBrush(p.Color(p.Background));
        Surface.SetValue(TextBlock.FontFamilyProperty, new FontFamily(p.Font));
        double corners = shownTheme == "retro" ? 0 : shownTheme == "minimalist" ? 2 : 5;
        Surface.Resources["ControlCornerRadius"] = new CornerRadius(corners);
        SendButton.CornerRadius = new CornerRadius(corners);
        if (Prompt.Parent is Grid composer && composer.Parent is Border composerFrame)
            composerFrame.CornerRadius = new CornerRadius(shownTheme == "retro" ? 0 : shownTheme == "minimalist" ? 3 : 11);
        string headerText = shownTheme is "retro" or "xp" ? "#ffffff" : p.Text;
        ((SolidColorBrush)Surface.Resources["HeaderText"]).Color = p.Color(headerText);
        var headerFill = (LinearGradientBrush)Surface.Resources["HeaderFill"];
        var headerColors = shownTheme switch
        {
            "retro" => ("#0a246a", "#8ab5e1"),
            "xp" => ("#1255c8", "#2571d5"),
            "vista" => ("#edfaff", "#9ec6dc"),
            _ => (p.Panel, p.Panel)
        };
        headerFill.GradientStops[0].Color = p.Color(headerColors.Item1);
        headerFill.GradientStops[1].Color = p.Color(headerColors.Item2);
        DesktopTitle.Foreground = (Brush)Surface.Resources["HeaderText"];
        ToolTipService.SetToolTip(DesktopTitle, p.Motto);
        ThemeMotto.Text = p.Motto;
        FullOrb.SetTheme(shownTheme);
        CompactOrb.SetTheme(shownTheme);
        previewOrb?.SetTheme(shownTheme);
        foreach (var button in WindowTools.Children.OfType<Button>()) button.Foreground = (Brush)Surface.Resources["HeaderText"];
        if (HistoryButton.Content is Microsoft.UI.Xaml.Shapes.Path historyIcon)
            historyIcon.Stroke = (Brush)Surface.Resources["HeaderText"];
        var roles = new Dictionary<string, string>
        {
            ["Muted"] = p.Muted, ["Mint"] = p.Accent, ["Ember"] = p.Secondary, ["BreathRed"] = p.Danger,
            ["Panel"] = p.Panel, ["Edge"] = p.Line, ["MessageTitle"] = p.Text, ["Text"] = p.Text,
            ["ChatBubble"] = p.Bubble, ["ChatCanvas"] = p.Background, ["HistorySurface"] = p.Inset,
            ["ActiveTile"] = p.Accent, ["ThinkingTile"] = p.Secondary
        };
        foreach (var (key, hex) in roles)
        {
            var color = p.Color(hex);
            if (key is "ActiveTile" or "ThinkingTile") color.A = 30;
            if (key == "ChatCanvas") color.A = shownEffect == "none" ? (byte)255 : (byte)36;
            if (key == "ChatBubble" && shownTheme == "minimalist") color.A = 0;
            ((SolidColorBrush)Surface.Resources[key]).Color = color;
        }
        var semantic = new Dictionary<string, string>
        {
            ["panel"] = p.Panel, ["inset"] = p.Inset, ["line"] = p.Line, ["control"] = p.Control,
            ["hover"] = p.Hover, ["text"] = p.Text, ["muted"] = p.Muted
        };
        foreach (var (brush, role) in appearanceBrushes) brush.Color = p.Color(semantic[role]);
        foreach (var entry in SendButton.Resources)
            if (entry.Value is SolidColorBrush brush)
                brush.Color = p.Color(entry.Key.ToString()!.Contains("Foreground", StringComparison.Ordinal) ? p.Background : p.Secondary);
        StyleWindowTitleBar(AppWindow);
        foreach (var window in panelWindows.Values)
        {
            if (window.Content is FrameworkElement root)
            {
                root.RequestedTheme = Surface.RequestedTheme;
                root.Resources["ControlCornerRadius"] = new CornerRadius(corners);
            }
            StyleWindowTitleBar(window.AppWindow);
        }
        RebuildAmbientBackground();
        RequestGraphicsRenderer();
        UpdateWorkerPanel();
    }

    private void StyleWindowTitleBar(AppWindow window)
    {
        var p = PhoenixAppearance.Themes[shownTheme];
        bool classic = shownTheme == "retro";
        var title = window.TitleBar;
        title.ButtonBackgroundColor = title.ButtonInactiveBackgroundColor = classic ? p.Color(p.Control) : Microsoft.UI.Colors.Transparent;
        title.ButtonForegroundColor = classic ? p.Color(p.Text) : ((SolidColorBrush)Surface.Resources["HeaderText"]).Color;
        title.ButtonInactiveForegroundColor = title.ButtonForegroundColor;
        title.ButtonHoverBackgroundColor = p.Color(shownTheme == "xp" ? "#2467c2" : p.Hover);
        title.ButtonPressedBackgroundColor = p.Color(shownTheme == "xp" ? "#154794" : p.Control);
    }

    private Expander AppearanceSettings()
    {
        string originalTheme = shownTheme, originalEffect = shownEffect;
        bool originalMotion = shownMotion;
        double originalStrength = shownStrength;
        string[] themes = PhoenixAppearance.Themes.Keys.ToArray();
        var theme = new PhoenixPicker { Header = "Theme", ItemsSource = themes.Select(id => PhoenixAppearance.Themes[id].Name).ToArray(),
            SelectedIndex = Array.IndexOf(themes, shownTheme), HorizontalAlignment = HorizontalAlignment.Stretch };
        var effect = new PhoenixPicker { Header = "Background", ItemsSource = PhoenixAppearance.Effects.Select(item => item.Name).ToArray(),
            SelectedIndex = Array.FindIndex(PhoenixAppearance.Effects, item => item.Id == shownEffect), HorizontalAlignment = HorizontalAlignment.Stretch };
        var motion = new ToggleSwitch { Header = "Animation", IsOn = shownMotion, OnContent = "On", OffContent = "Off" };
        var strength = new Slider { Header = "Background strength", Minimum = 0.15, Maximum = 1, StepFrequency = 0.05, Value = shownStrength };
        var motto = new TextBlock { Text = PhoenixAppearance.Themes[shownTheme].Motto, TextWrapping = TextWrapping.Wrap,
            FontSize = 12, Foreground = (Brush)Surface.Resources["Muted"] };
        void Preview()
        {
            ApplyAppearance(themes[theme.SelectedIndex], PhoenixAppearance.Effects[effect.SelectedIndex].Id, motion.IsOn, strength.Value);
            motto.Text = PhoenixAppearance.Themes[shownTheme].Motto;
        }
        theme.SelectionChanged += (_, _) => Preview();
        effect.SelectionChanged += (_, _) => Preview();
        motion.Toggled += (_, _) => Preview();
        strength.ValueChanged += (_, _) => Preview();
        var body = new StackPanel { Spacing = 12, Children = { theme, motto, effect, strength, motion,
            new TextBlock { Text = "Preview changes instantly. Animation follows Windows reduced-motion settings and pauses in the tray.",
                FontSize = 12, TextWrapping = TextWrapping.Wrap, Foreground = (Brush)Surface.Resources["Muted"] } } };
        var expander = new Expander { Header = "Appearance", Content = body, HorizontalAlignment = HorizontalAlignment.Stretch };
        appearanceSettingsCommit = () =>
        {
            var previous = (workspace.AppearanceTheme, workspace.BackgroundEffect, workspace.AppearanceMotion, workspace.BackgroundStrength);
            workspace.AppearanceTheme = shownTheme;
            workspace.BackgroundEffect = shownEffect;
            workspace.AppearanceMotion = shownMotion;
            workspace.BackgroundStrength = shownStrength;
            if (!SaveWorkspace())
            {
                (workspace.AppearanceTheme, workspace.BackgroundEffect, workspace.AppearanceMotion, workspace.BackgroundStrength) = previous;
                throw new IOException("Could not save the appearance setting.");
            }
            originalTheme = shownTheme;
            originalEffect = shownEffect;
            originalMotion = shownMotion;
            originalStrength = shownStrength;
        };
        appearanceSettingsRollback = () => ApplyAppearance(originalTheme, originalEffect, originalMotion, originalStrength);
        return expander;
    }

    private Action? appearanceSettingsCommit, appearanceSettingsRollback;

    private void AmbientCanvas_SizeChanged(object sender, SizeChangedEventArgs args)
    {
        if (AmbientCanvas is not null && args.NewSize.Width > 0 && args.NewSize.Height > 0)
            RebuildAmbientBackground();
    }

    private void UpdateAmbientMotion()
    {
        if (graphicsReady) { UpdateGraphicsRenderer(); return; }
        if (closing.IsCancellationRequested || !shownMotion || !appearanceSystem.AnimationsEnabled ||
            HiddenInTray || compact || !AppearanceActive || shownEffect == "none")
            ambientMotion.Pause();
        else if (ambientMotion.GetCurrentState() == ClockState.Stopped) ambientMotion.Begin();
        else ambientMotion.Resume();
    }

    private void RebuildAmbientBackground()
    {
        if (graphicsReady) { UpdateGraphicsRenderer(); return; }
        ambientMotion.Stop();
        ambientMotion.Children.Clear();
        AmbientCanvas.Children.Clear();
        AmbientCanvas.Opacity = shownStrength;
        pointerGlow = null;
        double width = AmbientCanvas.ActualWidth, height = AmbientCanvas.ActualHeight;
        if (width < 1 || height < 1 || shownEffect == "none") return;
        AmbientCanvas.Clip = new RectangleGeometry { Rect = new Rect(0, 0, width, height) };
        var p = PhoenixAppearance.Themes[shownTheme];
        Brush Brush(string hex) => new SolidColorBrush(p.Color(hex));
        void Animate(DependencyObject target, string property, double from, double to, double seconds,
            bool reverse = true, double delay = 0)
        {
            var animation = new DoubleAnimation { From = from, To = to, Duration = TimeSpan.FromSeconds(seconds),
                BeginTime = TimeSpan.FromSeconds(delay), AutoReverse = reverse, RepeatBehavior = RepeatBehavior.Forever };
            Storyboard.SetTarget(animation, target);
            Storyboard.SetTargetProperty(animation, property);
            ambientMotion.Children.Add(animation);
        }
        void Glow(double x, double y, double size, string hex, double opacity, double duration)
        {
            var color = p.Color(hex);
            var transparent = color; transparent.A = 0;
            var shape = new Ellipse { Width = size, Height = size, Opacity = opacity,
                Fill = new RadialGradientBrush { Center = new Point(0.5, 0.5), RadiusX = 0.5, RadiusY = 0.5,
                    GradientStops = { new GradientStop { Color = color }, new GradientStop { Color = transparent, Offset = 1 } } },
                RenderTransform = new TranslateTransform() };
            Canvas.SetLeft(shape, x); Canvas.SetTop(shape, y); AmbientCanvas.Children.Add(shape);
            Animate(shape.RenderTransform, "X", -size * 0.08, size * 0.13, duration);
            Animate(shape.RenderTransform, "Y", 0, size * 0.1, duration * 0.8);
        }
        if (shownEffect is "aurora" or "mesh" or "blobs" or "waves")
        {
            double size = Math.Max(width, height) * (shownEffect == "blobs" ? 0.65 : 1.1);
            if (shownEffect is "aurora" or "waves")
            {
                Glow(-width * 0.2, -height * 0.15, size, p.Glow, 0.7, 18);
                ((Ellipse)AmbientCanvas.Children[^1]).Height = size * 0.55;
                Glow(width * 0.3, height * 0.12, size * 0.9, p.Accent, 0.6, 25);
                ((Ellipse)AmbientCanvas.Children[^1]).Height = size * 0.4;
            }
            else if (shownEffect == "mesh")
            {
                Glow(-size * 0.25, -size * 0.4, size, p.Glow, 0.7, 22);
                Glow(width - size * 0.7, height - size * 0.75, size, p.Accent, 0.6, 28);
                Glow(width * 0.23, -size * 0.2, size * 0.8, p.Secondary, 0.5, 19);
            }
            else
            {
                Glow(width * 0.05, height * 0.1, size, p.Glow, 0.8, 15);
                Glow(width * 0.6, height * 0.4, size * 0.8, p.Accent, 0.7, 20);
                Glow(width * 0.4, -height * 0.2, size * 0.75, p.Secondary, 0.6, 18);
            }
        }
        else if (shownEffect == "dots")
        {
            double spacing = Math.Max(38, Math.Sqrt(width * height / 400));
            for (double x = 20; x < width; x += spacing)
                for (double y = 20; y < height; y += spacing)
                {
                    var dot = new Ellipse { Width = 2, Height = 2, Fill = Brush(p.Muted), Opacity = 0.5 };
                    Canvas.SetLeft(dot, x); Canvas.SetTop(dot, y); AmbientCanvas.Children.Add(dot);
                }
            for (int i = 1; i < 5; i++) AmbientCanvas.Children.Add(new Line
                { X1 = 0, Y1 = height * i / 5, X2 = width, Y2 = height * i / 5, Stroke = Brush(p.Line), Opacity = 0.25 });
            Glow(width * 0.2, height * 0.2, 220, p.Accent, 0.35, 14);
            pointerGlow = (Ellipse)AmbientCanvas.Children[^1];
        }
        else if (shownEffect == "grain")
        {
            // One reusable texture keeps the visual tree small; only its opacity animates.
            var bitmap = new WriteableBitmap(512, 512);
            byte[] pixels = new byte[512 * 512 * 4];
            var random = new Random(42);
            for (int i = 0; i < pixels.Length; i += 4)
            {
                byte value = (byte)random.Next(101);
                pixels[i] = pixels[i + 1] = pixels[i + 2] = value;
                pixels[i + 3] = 100;
            }
            using (var stream = bitmap.PixelBuffer.AsStream()) stream.Write(pixels);
            bitmap.Invalidate();
            var grain = new Rectangle { Width = width, Height = height, Opacity = 0.3,
                Fill = new ImageBrush { ImageSource = bitmap, Stretch = Stretch.Fill } };
            AmbientCanvas.Children.Add(grain);
            Animate(grain, "Opacity", 0.2, 0.45, 0.7);
        }
        else if (shownEffect == "beams")
        {
            for (int i = 0; i < 5; i++)
            {
                var transform = new TranslateTransform();
                var beam = new Line { X1 = -90, Y1 = -90, X2 = 0, Y2 = 0, StrokeThickness = 1.5,
                    Stroke = new LinearGradientBrush { StartPoint = new Point(0, 0), EndPoint = new Point(1, 1),
                        GradientStops = { new GradientStop { Color = p.Color(p.Background) },
                            new GradientStop { Color = p.Color(p.Accent), Offset = 1 } } }, Opacity = 0.85, RenderTransform = transform };
                Canvas.SetLeft(beam, width * i / 5); AmbientCanvas.Children.Add(beam);
                Animate(transform, "X", -150, height + 100, 12 + i * 3, false, i * 1.2);
                Animate(transform, "Y", -150, height + 100, 12 + i * 3, false, i * 1.2);
            }
        }
        else if (shownEffect is "retro" or "boxes")
        {
            double horizon = height * 0.45;
            for (int i = -7; i <= 7; i++) AmbientCanvas.Children.Add(new Line
                { X1 = width / 2 + i * 9, Y1 = horizon, X2 = width / 2 + i * width / 6, Y2 = height,
                    Stroke = Brush(p.Accent), Opacity = 0.4 });
            for (int i = 0; i < 10; i++)
            {
                double y = horizon + (height - horizon) * Math.Pow(i / 10d, 2);
                var line = new Line { X1 = 0, X2 = width, Y1 = y, Y2 = y, Stroke = Brush(p.Accent), Opacity = 0.4,
                    RenderTransform = new TranslateTransform() };
                AmbientCanvas.Children.Add(line);
                Animate(line.RenderTransform, "Y", 0, (height - horizon) / 18, 5, false);
            }
        }
        else if (shownEffect == "matrix")
        {
            var random = new Random(17);
            const string alphabet = "010123456789ABCDEFアイウエオカキクケコ";
            int columns = (int)Math.Clamp(width / 24, 8, 48);
            for (int i = 0; i < columns; i++)
            {
                string rain = string.Join("\n", Enumerable.Range(0, 24).Select(_ => alphabet[random.Next(alphabet.Length)]));
                var transform = new TranslateTransform { Y = -random.NextDouble() * height };
                var column = new TextBlock { Text = rain, FontSize = 14, FontFamily = new FontFamily("Cascadia Mono"),
                    Foreground = new LinearGradientBrush { StartPoint = new Point(0, 0), EndPoint = new Point(0, 1),
                        GradientStops = { new GradientStop { Color = Microsoft.UI.Colors.Transparent },
                            new GradientStop { Color = p.Color("#42cc76"), Offset = 0.65 },
                            new GradientStop { Color = p.Color("#bbffce"), Offset = 1 } } },
                    Opacity = 0.45 + random.NextDouble() * 0.3, RenderTransform = transform };
                Canvas.SetLeft(column, i * width / columns);
                AmbientCanvas.Children.Add(column);
                Animate(transform, "Y", transform.Y, height + 30, 9 + random.NextDouble() * 9, false);
            }
        }
        ambientMotion.Begin();
        UpdateAmbientMotion();
    }
}
