// SPDX-License-Identifier: MIT

using System.Text;

namespace UpBox.Protocol;

/// <summary>A JSON value that is not an object, an array or a text, spelled as in the file: <c>12.50</c> stays so.</summary>
internal sealed record JsonToken(string Text);

/// <summary>The members of a JSON object in the order of the file.</summary>
internal sealed class JsonObject : List<KeyValuePair<string, object>>;

/// <summary>
/// The JSON of Rig Profile files. A value is a <see cref="JsonObject"/>, a <c>List&lt;object&gt;</c>, a string or a
/// <see cref="JsonToken"/>. Written here because the files must match those of Python's <c>json.dumps(indent=2,
/// ensure_ascii=False)</c> byte for byte, errors must name the line, and the .NET Framework has no parser of its own.
/// </summary>
internal sealed class Json
{
    private const int MaxDepth = 64;
    private readonly string text;
    private int at;

    private Json(string text) => this.text = text;

    /// <exception cref="RigProfileException">Not JSON. Names the line.</exception>
    public static object Parse(string text)
    {
        var json = new Json(text);
        object value = json.Value(0);
        if (json.Next() != '\0') throw json.Error("there is more text after the end");
        return value;
    }

    public static string Write(object value)
    {
        var s = new StringBuilder();
        Write(s, value, "\n");
        return s.Append('\n').ToString();
    }

    private static void Write(StringBuilder s, object value, string newLine)
    {
        string inner = newLine + "  ";
        string before = inner;
        switch (value)
        {
            case JsonObject { Count: > 0 } members:
                s.Append('{');
                foreach (KeyValuePair<string, object> m in members)
                {
                    s.Append(before);
                    WriteText(s, m.Key);
                    s.Append(": ");
                    Write(s, m.Value, inner);
                    before = "," + inner;
                }

                s.Append(newLine).Append('}');
                break;
            case List<object> { Count: > 0 } items:
                s.Append('[');
                foreach (object item in items)
                {
                    s.Append(before);
                    Write(s, item, inner);
                    before = "," + inner;
                }

                s.Append(newLine).Append(']');
                break;
            case JsonObject: s.Append("{}"); break;
            case List<object>: s.Append("[]"); break;
            case string t: WriteText(s, t); break;
            default: s.Append(((JsonToken)value).Text); break;
        }
    }

    private static void WriteText(StringBuilder s, string text)
    {
        s.Append('"');
        foreach (char c in text)
        {
            _ = c switch
            {
                '"' => s.Append("\\\""),
                '\\' => s.Append(@"\\"),
                '\n' => s.Append(@"\n"),
                '\r' => s.Append(@"\r"),
                '\t' => s.Append(@"\t"),
                '\b' => s.Append(@"\b"),
                '\f' => s.Append(@"\f"),
                < ' ' => s.Append(@"\u00").Append(((int)c).ToString("x2")),
                _ => s.Append(c),
            };
        }

        s.Append('"');
    }

    private RigProfileException Error(string what)
    {
        int line = 1;
        for (int i = 0; i < at && i < text.Length; i++) if (text[i] == '\n') line++;
        return new(what, null, line);
    }

    /// <summary>The next character that is not white space, without taking it. '\0' at the end.</summary>
    private char Next()
    {
        while (at < text.Length && text[at] is ' ' or '\t' or '\n' or '\r') at++;
        if (at == text.Length) return '\0';
        return text[at] == '\0' ? throw Error("there is a NUL character, the file is damaged") : text[at];
    }

    private bool Take(char c)
    {
        if (Next() != c) return false;
        at++;
        return true;
    }

    private void Expect(char c)
    {
        if (!Take(c)) throw Error(at == text.Length ? "the file ends too early" : c + " expected, found " + text[at]);
    }

    private object Value(int depth)
    {
        if (depth > MaxDepth) throw Error("too many levels");
        switch (Next())
        {
            case '\0': throw Error("the file ends too early");
            case '"': return Text();
            case '{':
                at++;
                var members = new JsonObject();
                var names = new HashSet<string>(StringComparer.Ordinal);
                if (Take('}')) return members;
                do
                {
                    if (Next() != '"') Expect('"');
                    string name = Text();
                    if (!names.Add(name)) throw Error("\"" + name + "\" is there twice");
                    Expect(':');
                    members.Add(new(name, Value(depth + 1)));
                }
                while (Take(','));
                Expect('}');
                return members;
            case '[':
                at++;
                var items = new List<object>();
                if (Take(']')) return items;
                do items.Add(Value(depth + 1));
                while (Take(','));
                Expect(']');
                return items;
            default: return Token();
        }
    }

    private JsonToken Token()
    {
        int start = at;
        while (at < text.Length && text[at] is (>= '0' and <= '9') or (>= 'a' and <= 'z') or (>= 'A' and <= 'Z') or '-' or '+' or '.') at++;
        string token = text.Substring(start, at - start);
        if (token is "true" or "false" or "null" || IsNumber(token)) return new(token);
        at = start;
        throw Error(token == "" ? "unexpected " + text[at] : token + " is not a JSON value");
    }

    private static bool IsNumber(string s)
    {
        int i = 0;
        if (i < s.Length && s[i] == '-') i++;
        if (i < s.Length && s[i] == '0') i++;
        else if (!Digits()) return false;
        if (i < s.Length && s[i] == '.')
        {
            i++;
            if (!Digits()) return false;
        }

        if (i < s.Length && s[i] is 'e' or 'E')
        {
            i++;
            if (i < s.Length && s[i] is '+' or '-') i++;
            if (!Digits()) return false;
        }

        return i == s.Length;

        bool Digits()
        {
            int start = i;
            while (i < s.Length && s[i] is >= '0' and <= '9') i++;
            return i > start;
        }
    }

    private string Text()
    {
        var s = new StringBuilder();
        for (at++; ; at++)
        {
            if (at == text.Length) throw Error("the file ends too early");
            char c = text[at];
            if (c == '"') break;
            if (c < ' ') throw Error("a text does not end on its line");
            s.Append(c == '\\' ? Escape() : c);
        }

        at++;
        for (int i = 0; i < s.Length; i++)
        {
            if (!char.IsSurrogate(s[i])) continue;
            if (i + 1 == s.Length || !char.IsSurrogatePair(s[i], s[i + 1])) throw Error("a text holds half a character");
            i++;
        }

        return s.ToString();
    }

    private char Escape()
    {
        at++;
        switch (at < text.Length ? text[at] : '\0')
        {
            case '"': return '"';
            case '\\': return '\\';
            case '/': return '/';
            case 'n': return '\n';
            case 'r': return '\r';
            case 't': return '\t';
            case 'b': return '\b';
            case 'f': return '\f';
            case 'u' when at + 4 < text.Length && text.Substring(at + 1, 4).All(Uri.IsHexDigit):
                at += 4;
                return (char)Convert.ToInt32(text.Substring(at - 3, 4), 16);
            default: throw Error("unknown \\ sequence in a text");
        }
    }
}
