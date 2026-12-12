using System;
using System.Collections;
using System.Collections.Generic;
using System.Globalization;
using System.Text;

namespace Zen
{
    /// <summary>
    /// A tiny JSON reader/writer for Zen's messages.
    /// Objects become Dictionary&lt;string, object&gt;, arrays List&lt;object&gt;,
    /// numbers double, plus string, bool and null.
    /// (Unity's JsonUtility can't read messages whose "data" changes type.)
    /// </summary>
    public static class MiniJson
    {
        public static object Parse(string json)
        {
            if (string.IsNullOrEmpty(json)) return null;
            var p = new Parser(json);
            try
            {
                var value = p.Value();
                p.Skip();
                return p.AtEnd ? value : null;
            }
            catch (FormatException)
            {
                return null;
            }
        }

        public static string Write(object value)
        {
            var sb = new StringBuilder();
            WriteValue(sb, value);
            return sb.ToString();
        }

        // ---- reading ---------------------------------------------------------------
        sealed class Parser
        {
            readonly string s;
            int i;

            public Parser(string s) { this.s = s; }
            public bool AtEnd => i >= s.Length;

            public void Skip()
            {
                while (i < s.Length && char.IsWhiteSpace(s[i])) i++;
            }

            char Peek()
            {
                Skip();
                if (i >= s.Length) throw new FormatException("unexpected end");
                return s[i];
            }

            void Expect(char c)
            {
                if (Peek() != c) throw new FormatException($"expected '{c}' at {i}");
                i++;
            }

            public object Value()
            {
                char c = Peek();
                switch (c)
                {
                    case '{': return Object();
                    case '[': return Array();
                    case '"': return String();
                    case 't': Word("true"); return true;
                    case 'f': Word("false"); return false;
                    case 'n': Word("null"); return null;
                    default: return Number();
                }
            }

            void Word(string w)
            {
                if (string.CompareOrdinal(s, i, w, 0, w.Length) != 0) throw new FormatException("bad literal");
                i += w.Length;
            }

            Dictionary<string, object> Object()
            {
                var d = new Dictionary<string, object>();
                Expect('{');
                if (Peek() == '}') { i++; return d; }
                while (true)
                {
                    string key = String();
                    Expect(':');
                    d[key] = Value();
                    char c = Peek();
                    i++;
                    if (c == '}') return d;
                    if (c != ',') throw new FormatException("expected , or }");
                }
            }

            List<object> Array()
            {
                var list = new List<object>();
                Expect('[');
                if (Peek() == ']') { i++; return list; }
                while (true)
                {
                    list.Add(Value());
                    char c = Peek();
                    i++;
                    if (c == ']') return list;
                    if (c != ',') throw new FormatException("expected , or ]");
                }
            }

            string String()
            {
                Expect('"');
                var sb = new StringBuilder();
                while (i < s.Length)
                {
                    char c = s[i++];
                    if (c == '"') return sb.ToString();
                    if (c != '\\') { sb.Append(c); continue; }
                    if (i >= s.Length) break;
                    char e = s[i++];
                    switch (e)
                    {
                        case 'n': sb.Append('\n'); break;
                        case 't': sb.Append('\t'); break;
                        case 'r': sb.Append('\r'); break;
                        case 'b': sb.Append('\b'); break;
                        case 'f': sb.Append('\f'); break;
                        case 'u':
                            if (i + 4 > s.Length) throw new FormatException("bad escape");
                            sb.Append((char)int.Parse(s.Substring(i, 4), NumberStyles.HexNumber));
                            i += 4;
                            break;
                        default: sb.Append(e); break;   // \" \\ \/
                    }
                }
                throw new FormatException("unterminated string");
            }

            double Number()
            {
                int start = i;
                while (i < s.Length && "+-0123456789.eE".IndexOf(s[i]) >= 0) i++;
                if (start == i) throw new FormatException($"unexpected '{s[i]}'");
                return double.Parse(s.Substring(start, i - start), NumberStyles.Float, CultureInfo.InvariantCulture);
            }
        }

        // ---- writing ---------------------------------------------------------------
        static void WriteValue(StringBuilder sb, object v)
        {
            switch (v)
            {
                case null: sb.Append("null"); break;
                case string str: WriteString(sb, str); break;
                case bool b: sb.Append(b ? "true" : "false"); break;
                case IDictionary dict:
                    sb.Append('{');
                    bool first = true;
                    foreach (DictionaryEntry kv in dict)
                    {
                        if (!first) sb.Append(',');
                        first = false;
                        WriteString(sb, kv.Key.ToString());
                        sb.Append(':');
                        WriteValue(sb, kv.Value);
                    }
                    sb.Append('}');
                    break;
                case IEnumerable list:
                    sb.Append('[');
                    bool firstItem = true;
                    foreach (var item in list)
                    {
                        if (!firstItem) sb.Append(',');
                        firstItem = false;
                        WriteValue(sb, item);
                    }
                    sb.Append(']');
                    break;
                case IFormattable num: sb.Append(num.ToString(null, CultureInfo.InvariantCulture)); break;
                default: WriteString(sb, v.ToString()); break;
            }
        }

        static void WriteString(StringBuilder sb, string str)
        {
            sb.Append('"');
            foreach (char c in str)
            {
                switch (c)
                {
                    case '"': sb.Append("\\\""); break;
                    case '\\': sb.Append("\\\\"); break;
                    case '\n': sb.Append("\\n"); break;
                    case '\r': sb.Append("\\r"); break;
                    case '\t': sb.Append("\\t"); break;
                    default:
                        if (c < ' ') sb.Append("\\u").Append(((int)c).ToString("x4"));
                        else sb.Append(c);
                        break;
                }
            }
            sb.Append('"');
        }

        // ---- handy readers for message fields -------------------------------------
        public static string Str(this Dictionary<string, object> d, string key, string fallback = "")
            => d != null && d.TryGetValue(key, out var v) && v != null ? v.ToString() : fallback;

        public static double Num(this Dictionary<string, object> d, string key, double fallback = 0)
            => d != null && d.TryGetValue(key, out var v) && v is double x ? x : fallback;

        public static bool Bool(this Dictionary<string, object> d, string key)
            => d != null && d.TryGetValue(key, out var v) && v is bool b && b;
    }
}
