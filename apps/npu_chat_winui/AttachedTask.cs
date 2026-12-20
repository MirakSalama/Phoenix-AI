using System.Text.RegularExpressions;

namespace NpuChat;

// Only the user's surrounding message can delegate instructions to a text file.
// Ordinary documents, images and tool output remain reference data.
internal static partial class AttachedTask
{
    internal static ChatAttachment? Resolve(string request, IReadOnlyList<ChatAttachment>? files)
    {
        if (files is not { Count: > 0 } || Negation().IsMatch(request) || !Delegation().IsMatch(request.Trim())) return null;
        var text = files.Where(file => !file.Image && !file.Truncated && file.Text.Length > 0 &&
            Path.GetExtension(file.Name).ToLowerInvariant() is ".txt" or ".md").ToArray();
        return text.Length == 1 ? text[0] : null;
    }

    [GeneratedRegex(@"\A(?:(?:please|okay|ok)[, ]+)?(?:(?:start|begin|go ahead|proceed|run it|do it)(?: now)?[.! ]*|(?:run|execute|perform|carry out|follow|do)\b[^\r\n]{0,180}\b(?:attached|attachment|pasted|file)\b[^\r\n]{0,80}[.! ]*)\z",
        RegexOptions.IgnoreCase | RegexOptions.CultureInvariant)]
    private static partial Regex Delegation();

    [GeneratedRegex(@"\A\s*(?:(?:please|okay|ok)[, ]+)?(?:do not|don't|don’t|never|not yet|instead of)\b", RegexOptions.IgnoreCase | RegexOptions.CultureInvariant)]
    private static partial Regex Negation();
}
