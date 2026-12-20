using System.Diagnostics;
using System.Text.Json;
using Microsoft.UI.Xaml;
using Microsoft.Web.WebView2.Core;

namespace NpuChat;

public sealed partial class MainWindow
{
    private const string EffectsHost = "phoenix-effects.local";
    private bool graphicsStarted, graphicsReady, graphicsClosed;
    private string? graphicsConfiguration;
    private long graphicsPointerTime;

    private void RequestGraphicsRenderer()
    {
        if (graphicsStarted || shownEffect == "none" || closing.IsCancellationRequested) return;
        AmbientWebView.Visibility = Visibility.Visible;
        if (AmbientWebView.IsLoaded) _ = InitializeGraphicsAsync();
    }

    private async void AmbientWebView_Loaded(object sender, RoutedEventArgs args) => await InitializeGraphicsAsync();

    private async Task InitializeGraphicsAsync()
    {
        if (graphicsStarted || shownEffect == "none" || closing.IsCancellationRequested) return;
        graphicsStarted = true;
        try
        {
            var environment = await CoreWebView2Environment.CreateWithOptionsAsync(null, Path.Combine(LocalWorkspace.Folder, "EffectsRuntime"), null);
            if (closing.IsCancellationRequested) return;
            await AmbientWebView.EnsureCoreWebView2Async(environment);
            if (closing.IsCancellationRequested) { CloseGraphicsRenderer(); return; }
            var core = AmbientWebView.CoreWebView2;
            core.Settings.AreDefaultContextMenusEnabled = false;
            core.Settings.AreDevToolsEnabled = false;
            core.Settings.AreHostObjectsAllowed = false;
            core.Settings.IsStatusBarEnabled = false;
            core.Settings.IsZoomControlEnabled = false;
            core.Settings.AreBrowserAcceleratorKeysEnabled = false;
            core.SetVirtualHostNameToFolderMapping(EffectsHost, Path.Combine(AppContext.BaseDirectory, "WebChat"), CoreWebView2HostResourceAccessKind.Deny);
            core.PermissionRequested += (_, permission) => permission.State = CoreWebView2PermissionState.Deny;
            core.DownloadStarting += (_, download) => download.Cancel = true;
            core.NewWindowRequested += (_, popup) => popup.Handled = true;
            core.NavigationStarting += (_, navigation) =>
                navigation.Cancel = navigation.Uri != "about:blank" && !IsEffectsAsset(navigation.Uri);
            core.AddWebResourceRequestedFilter("*", CoreWebView2WebResourceContext.All);
            core.WebResourceRequested += (_, request) =>
            {
                if (!IsEffectsAsset(request.Request.Uri) && !request.Request.Uri.StartsWith("data:image/", StringComparison.Ordinal))
                    request.Response = environment.CreateWebResourceResponse(null, 403, "Blocked", "Content-Type: text/plain");
            };
            core.WebMessageReceived += (_, message) =>
            {
                using var json = JsonDocument.Parse(message.WebMessageAsJson);
                if (json.RootElement.ValueKind != JsonValueKind.String) return;
                if (json.RootElement.GetString() == "phoenix-effects-failed") { UseNativeGraphicsFallback("effect module failed"); return; }
                if (json.RootElement.GetString() != "phoenix-effects-ready") return;
                graphicsReady = true;
                ambientMotion.Stop();
                AmbientCanvas.Visibility = Visibility.Collapsed;
                AmbientWebView.Opacity = 1;
                UpdateGraphicsRenderer();
                DiagnosticLog.Write("ui", "Shared background renderer ready; local assets only.");
            };
            core.NavigationCompleted += (_, navigation) =>
            {
                if (!navigation.IsSuccess) UseNativeGraphicsFallback($"navigation {navigation.WebErrorStatus}");
            };
            core.ProcessFailed += (_, failure) => UseNativeGraphicsFallback($"process {failure.ProcessFailedKind}");
            AmbientWebView.Source = new Uri($"https://{EffectsHost}/scene.html");
        }
        catch (Exception error) { UseNativeGraphicsFallback(error.GetType().Name); }
    }

    private static bool IsEffectsAsset(string address) => Uri.TryCreate(address, UriKind.Absolute, out var uri) &&
        uri.Scheme == "https" && uri.Host == EffectsHost;

    private void UpdateGraphicsRenderer()
    {
        if (!graphicsReady || graphicsClosed || closing.IsCancellationRequested) return;
        bool visible = !HiddenInTray && !compact && shownEffect != "none";
        string configuration = JsonSerializer.Serialize(new
        {
            theme = shownTheme, backgroundEffect = shownEffect, backgroundStrength = shownStrength,
            appearanceMotion = visible && shownMotion && appearanceSystem.AnimationsEnabled && AppearanceActive
        });
        if (configuration != graphicsConfiguration)
        {
            AmbientWebView.CoreWebView2.PostWebMessageAsJson(configuration);
            graphicsConfiguration = configuration;
        }
        AmbientWebView.Visibility = visible ? Visibility.Visible : Visibility.Collapsed;
    }

    private void ForwardGraphicsPointer(double x, double y)
    {
        if (!graphicsReady || graphicsClosed || !shownMotion || !AppearanceActive || shownEffect is not ("dots" or "boxes")) return;
        if (Stopwatch.GetElapsedTime(graphicsPointerTime).TotalMilliseconds < 33) return;
        graphicsPointerTime = Stopwatch.GetTimestamp();
        AmbientWebView.CoreWebView2.PostWebMessageAsJson(JsonSerializer.Serialize(new { type = "pointer", x, y }));
    }

    private void UseNativeGraphicsFallback(string reason)
    {
        if (closing.IsCancellationRequested || graphicsClosed) return;
        DiagnosticLog.Write("ui", $"Shared background unavailable: {reason}; using native background.");
        graphicsReady = false;
        CloseGraphicsRenderer();
        AmbientWebView.Visibility = Visibility.Collapsed;
        AmbientCanvas.Visibility = Visibility.Visible;
        RebuildAmbientBackground();
    }

    private void CloseGraphicsRenderer()
    {
        if (graphicsClosed) return;
        graphicsClosed = true;
        AmbientWebView.Close();
    }
}
