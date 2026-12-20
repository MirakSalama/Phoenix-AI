using System.Globalization;

namespace NpuChat;

// Numeric expressions only. No script interpreter, identifiers, file access or I/O.
internal sealed class TaskArithmetic(string source, IReadOnlyDictionary<string, double>? variables = null)
{
    private int position, depth;
    internal static double Evaluate(string expression)
        => Evaluate(expression, null);

    private static double Evaluate(string expression, IReadOnlyDictionary<string, double>? variables)
    {
        if (expression.Length is 0 or > 1000) throw new InvalidOperationException("Use 1–1000 characters per expression.");
        var parser = new TaskArithmetic(expression, variables);
        double value = parser.Sum();
        parser.Space();
        if (parser.position != expression.Length || !double.IsFinite(value))
            throw new InvalidOperationException("Use finite numeric arithmetic with + - * / ^ and parentheses.");
        return value;
    }
    internal static (string Expression, double Value)[] EvaluateBatch(IEnumerable<string> expressions)
    {
        var values = new Dictionary<string, double>(StringComparer.Ordinal);
        var results = new List<(string, double)>();
        foreach (string original in expressions)
        {
            string expression = original;
            string? name = null;
            if (expression.IndexOf('=') is int equals && equals >= 0)
            {
                name = expression[..equals].Trim();
                if (name.Length is 0 or > 64 || !char.IsAsciiLetter(name[0]) ||
                    name.Any(character => !char.IsAsciiLetterOrDigit(character) && character != '_'))
                    throw new InvalidOperationException("Use a simple label before '='. No code or function calls are supported.");
                expression = expression[(equals + 1)..];
            }
            double value = Evaluate(expression, values);
            if (name is not null) values[name] = value;
            results.Add((original, value));
        }
        return results.ToArray();
    }
    private void Space() { while (position < source.Length && char.IsWhiteSpace(source[position])) position++; }
    private bool Take(char token)
    {
        Space();
        if (position >= source.Length || source[position] != token) return false;
        position++; return true;
    }
    private double Sum()
    {
        double value = Product();
        while (true) { if (Take('+')) value += Product(); else if (Take('-')) value -= Product(); else return value; }
    }
    private double Product()
    {
        double value = Unary();
        while (true) { if (Take('*')) value *= Unary(); else if (Take('/')) value /= Unary(); else return value; }
    }
    private double Unary()
    {
        if (++depth > 48) throw new InvalidOperationException("Expression nesting is too deep.");
        try
        {
            if (Take('+')) return Unary();
            if (Take('-')) return -Unary();
            double value = Atom();
            return Take('^') ? Math.Pow(value, Unary()) : value;
        }
        finally { depth--; }
    }
    private double Atom()
    {
        if (Take('('))
        {
            double value = Sum();
            if (!Take(')')) throw new InvalidOperationException("Missing closing parenthesis.");
            return value;
        }
        Space(); int start = position;
        if (position < source.Length && char.IsAsciiLetter(source[position]))
        {
            while (position < source.Length && (char.IsAsciiLetterOrDigit(source[position]) || source[position] == '_')) position++;
            string name = source[start..position];
            if (variables is not null && variables.TryGetValue(name, out double value)) return value;
            throw new InvalidOperationException($"Unknown value '{name}'. Define it earlier in the same batch, or substitute the numeric value.");
        }
        while (position < source.Length && (char.IsAsciiDigit(source[position]) || source[position] == '.')) position++;
        if (start == position || !double.TryParse(source[start..position], NumberStyles.AllowDecimalPoint,
            CultureInfo.InvariantCulture, out double number)) throw new InvalidOperationException("Expected a number.");
        return number;
    }
}
