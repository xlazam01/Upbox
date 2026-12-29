// SPDX-License-Identifier: MIT

using System.Collections.Concurrent;

namespace UpBox.Protocol.Tests;

/// <summary>
/// A box behind fake links: it locks until identified and answers like the firmware. Every opening gives a new link;
/// <see cref="Sent"/> holds what arrived over all of them.
/// </summary>
public sealed class FakeBox
{
    public const string Serial = "51AB00000001";

    private readonly ConcurrentQueue<string> sent = new();
    private volatile bool identified;
    private volatile FakeLink? link;

    public string Identity { get; set; } = "UPBOX,BASE1,FW0.1.0,1," + Serial + ",1F";

    /// <summary>Answers of an identified box, without their <c>#</c>. A missing one is <c>ERR,10</c>, null is silence.</summary>
    public ConcurrentDictionary<string, string?> Answers { get; } = new() { [":25#"] = "OK", [":33#"] = "S,1,0,1,0" };

    /// <summary>Called for each command before it is answered.</summary>
    public Action<string> OnCommand { get; set; } = _ => { };

    public LinkException? OpenError { get; set; }

    public int Openings { get; private set; }

    public string[] Sent => [.. sent];

    /// <summary>A reset that keeps the port open, as after a brown-out behind a USB hub.</summary>
    public void Restart() => identified = false;

    public void Unplug() => link!.Unplug();

    /// <summary>Something that should have come earlier.</summary>
    public void Late(string bytes, int afterMs = 0) => link!.Send(bytes, afterMs);

    public ILink Open(string port)
    {
        Openings++;
        identified = false;
        var l = new FakeLink(port) { OpenError = OpenError };
        l.OnCommand = command =>
        {
            sent.Enqueue(command);
            OnCommand(command);
            string? answer = Answers.TryGetValue(command, out string? a) ? a : "ERR,10";
            if (command == ":32#" && answer == "ERR,10") (answer, identified) = (Identity, true);
            else if (!identified && command != ":25#" && answer != null) answer = "ERR,16";
            if (answer != null) l.Send(answer + "#");
        };
        return link = l;
    }
}
