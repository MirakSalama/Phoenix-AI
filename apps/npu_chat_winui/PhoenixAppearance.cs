using System.Text.Json;
using Windows.UI;

namespace NpuChat;

internal sealed record PhoenixPalette(string Name, bool Light, string Background, string Panel, string Inset,
    string Control, string Hover, string Line, string Text, string Muted, string Accent, string Secondary,
    string Bubble, string Glow, string Danger, string Font, string Motto)
{
    internal Color Color(string hex) => Windows.UI.Color.FromArgb(255,
        Convert.ToByte(hex.Substring(1, 2), 16), Convert.ToByte(hex.Substring(3, 2), 16), Convert.ToByte(hex.Substring(5, 2), 16));
}

internal static class PhoenixAppearance
{
    internal static readonly IReadOnlyDictionary<string, PhoenixPalette> Themes =
        JsonSerializer.Deserialize<Dictionary<string, PhoenixPalette>>(
            File.ReadAllText(Path.Combine(AppContext.BaseDirectory, "WebChat", "themes.json")),
            new JsonSerializerOptions { PropertyNameCaseInsensitive = true })
        ?? throw new InvalidDataException("The Phoenix theme palettes are missing.");

    internal static readonly (string Id, string Name)[] Effects =
    [
        ("none", "Off"), ("aurora", "Aurora"), ("mesh", "Mesh gradient"), ("blobs", "Floating blur blobs"),
        ("grain", "Noise & film grain"), ("dots", "Dotted glow"), ("waves", "Flowing waves"), ("boxes", "Interactive boxes"),
        ("beams", "Beams & meteors"), ("retro", "Retro perspective grid"), ("matrix", "Matrix rain")
    ];
}
