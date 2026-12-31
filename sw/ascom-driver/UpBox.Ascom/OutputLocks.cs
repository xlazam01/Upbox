// SPDX-License-Identifier: GPL-3.0-or-later

using UpBox.Protocol;

namespace UpBox.Ascom;

/// <summary>Why ASCOM programs may not switch a Power Output now.</summary>
internal enum OutputLock
{
    None,

    /// <summary>By the user, with <c>po.n.protect</c>.</summary>
    Protected,

    /// <summary>The box then runs without its stored settings, and answers 0 for an output that the user has protected.</summary>
    SafeMode,

    /// <summary>The box may have started again, and has not told yet what counts now.</summary>
    NotKnown,
}

/// <summary>
/// Which Power Outputs the programs may switch. An output is free only if the box has said both that it is not in safe mode
/// and that the output is not protected, in any order, since it was identified last. The box enters and leaves safe mode
/// only with a restart, and after a restart it answers nothing else before it is identified. So no answer from before a
/// restart can count for the time after it.
/// </summary>
internal sealed class OutputLocks
{
    private const int Identify = 32;

    private readonly object gate = new(); // both
    private readonly bool?[] isProtected = new bool?[OutputSettings.MaxOutputs]; // null: not told since the last identification
    private bool? isSafeMode;

    /// <summary>Called for each command, in their order, on the thread that talks to the box.</summary>
    public void Add(Traffic traffic)
    {
        lock (gate)
        {
            if (CommandInfo.NumberOf(traffic.Command) == Identify) // also without an answer, and also one that a program has sent
            {
                isSafeMode = null;
                Array.Clear(isProtected, 0, isProtected.Length);
            }
            else if (traffic.Command == Polls.Status.Command)
            {
                if (traffic.Reply.Kind == ReplyKind.Value && BoxStatus.Parse(traffic.Reply.Text) is { } status)
                    isSafeMode = status.Flags.HasFlag(BoxFlags.SafeMode);
            }
            else if (OutputSettings.OutputOfProtection(traffic.Command) is { } output)
            {
                if (traffic.Reply.Kind == ReplyKind.Value && traffic.Reply.Text is "0" or "1") isProtected[output - 1] = traffic.Reply.Text == "1";
                else if (traffic.Reply.Kind == ReplyKind.Error && traffic.Reply.ErrorCode != BoxError.NotIdentified) isProtected[output - 1] = true;
            }
        }
    }

    /// <summary>
    /// What the box has told since it was identified last, which is the default in safe mode, or null. Not enough to switch.
    /// </summary>
    public bool? IsProtected(int output)
    {
        lock (gate) return isProtected[output - 1];
    }

    /// <param name="output">1 is the Host Output.</param>
    public OutputLock Of(int output)
    {
        lock (gate)
        {
            return isSafeMode == true ? OutputLock.SafeMode
                : isSafeMode == null || isProtected[output - 1] is not { } known ? OutputLock.NotKnown
                : known ? OutputLock.Protected : OutputLock.None;
        }
    }
}
