// SPDX-License-Identifier: MIT

using System.Diagnostics;
using System.Text;

namespace UpBox.Protocol;

/// <summary>
/// Sends one command and waits for its answer (PROTOCOL section 2). It knows frames, not their meaning, and it
/// never repeats a command. Used by one thread at a time.
/// </summary>
public sealed class Channel(ILink link) : IDisposable
{
    /// <summary>Characters between <c>:</c> and <c>#</c>.</summary>
    public const int MaxCommandLength = 62;

    /// <summary>What a Host discards after opening: it can be an answer meant for the Host before (HS-01).</summary>
    private const int SettleMs = 100;

    private const int MaxAnswerLength = 255;
    private const string Identify = ":32#";
    private const string IdentityPrefix = "UPBOX,";

    private readonly byte[] buffer = new byte[256];

    public string Name => link.Name;

    /// <summary>
    /// An answer is missing or was not understood, so the next one to arrive may belong to an older command.
    /// Answers have no number. Only the one to <c>:32#</c> is unmistakable, so <see cref="Exchange"/> it, with
    /// <c>expect</c>, before anything else.
    /// </summary>
    public bool OutOfStep { get; internal set; }

    /// <exception cref="LinkException">It cannot be opened.</exception>
    public void Open()
    {
        link.Open();
        Discard(SettleMs);
    }

    /// <summary>
    /// Sends <paramref name="command"/>, for example <c>:33#</c>, and returns within <paramref name="timeoutMs"/>.
    /// Answers that <paramref name="expect"/> refuses are skipped as late answers to older commands.
    /// </summary>
    /// <exception cref="ArgumentException">Not a command; nothing was sent.</exception>
    /// <exception cref="LinkException">The link is broken.</exception>
    public Reply Exchange(string command, int timeoutMs, Func<string, bool>? expect = null)
    {
        if (WhyNotACommand(command) is { } why) throw new ArgumentException(why, nameof(command));
        if (expect == null && command != Identify) expect = text => !text.StartsWith(IdentityPrefix, StringComparison.Ordinal);

        Discard(0);
        link.Write(Encoding.ASCII.GetBytes(command));
        return Read(timeoutMs, expect);
    }

    /// <summary>The next answer, without a command. As <see cref="Exchange"/> otherwise.</summary>
    internal Reply Read(int timeoutMs, Func<string, bool>? expect)
    {
        OutOfStep = true; // until the answer is here
        var answer = new StringBuilder();
        var waited = Stopwatch.StartNew();
        while (true)
        {
            int left = timeoutMs - (int)waited.ElapsedMilliseconds;
            if (left <= 0) return new(answer.Length == 0 ? ReplyKind.NoAnswer : ReplyKind.Garbage, answer.ToString());

            int n = link.Read(buffer, left);
            for (int i = 0; i < n; i++)
            {
                if (buffer[i] != '#')
                {
                    if (answer.Length == MaxAnswerLength) return new(ReplyKind.Garbage, answer.ToString());
                    answer.Append((char)buffer[i]);
                    continue;
                }

                string text = answer.ToString();
                answer.Clear();
                if (expect != null && !expect(text)) continue;
                Reply reply = Reply.Parse(text);
                OutOfStep = reply.Kind == ReplyKind.Garbage || i + 1 < n; // more than one answer: which was ours?
                return reply;
            }
        }
    }

    /// <summary>Null for a well-formed command, otherwise what is wrong with it.</summary>
    public static string? WhyNotACommand(string command)
    {
        if (command.Length < 4 || command[0] != ':' || command[command.Length - 1] != '#' || !IsDigit(command[1]) || !IsDigit(command[2]))
            return "A command looks like :33# or :61,2,1#.";
        if (command.Length - 2 > MaxCommandLength) return "A command has at most " + MaxCommandLength + " characters between : and #.";
        for (int i = 1; i < command.Length - 1; i++)
        {
            if (command[i] is < ' ' or > '~' or ':' or '#') return "A command is plain ASCII, with : and # only at its ends.";
        }

        return null;

        static bool IsDigit(char c) => c is >= '0' and <= '9';
    }

    public void Dispose() => link.Dispose();

    /// <summary>Throws away what has arrived, and what arrives within <paramref name="forMs"/>.</summary>
    private void Discard(int forMs)
    {
        const int babbleMs = 500; // a port that never stops sending must not hold us here
        var waited = Stopwatch.StartNew();
        while (true)
        {
            int left = Math.Max(0, forMs - (int)waited.ElapsedMilliseconds);
            if (link.Read(buffer, left) == 0 && left == 0) return;
            if (waited.ElapsedMilliseconds > forMs + babbleMs) return;
        }
    }
}
