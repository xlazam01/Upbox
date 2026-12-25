// SPDX-License-Identifier: GPL-3.0-or-later

using UpBox.Protocol;

namespace UpBox.Ascom;

/// <summary>
/// Reports once when a fault switches a Power Output off, during one connection of the driver to the box, and again when
/// it trips after a clear. It looks at every answer and not at the snapshots: an output that is cleared, switched on and
/// trips again within one call reads the same before and after it.
/// </summary>
/// <remarks>
/// A retry of the box itself (<c>po.n.retry</c>) that trips again is reported only if a poll has seen the output on in
/// between. After a hard short it is on for about 0.1 s, so most polls miss it. The first report is enough (#476).
/// </remarks>
/// <param name="tripped">Gets the output, 1 being the Host Output, and why it is off.</param>
internal sealed class FaultWatch(Action<int, string> tripped)
{
    // The outputs whose fault is known. Null until the first reading: a fault that was there before is not news.
    private HashSet<int>? known;

    /// <summary>Called for each command, in their order, on the thread that talks to the box.</summary>
    public void Add(Traffic traffic)
    {
        if (traffic.Command == Polls.PowerOutputs.Command)
        {
            if (traffic.Reply.Kind == ReplyKind.Value && PowerOutputs.Parse(traffic.Reply.Text) is { } now) Read(now.Outputs);
        }
        else if (traffic.Reply.Kind == ReplyKind.Ok && EndsFaultOf(traffic.Command) is { } output) known?.Remove(output);
    }

    private void Read(IReadOnlyList<PowerOutput> outputs)
    {
        bool isFirst = known == null;
        known ??= [];
        for (int output = 1; output <= outputs.Count; output++)
        {
            PowerOutputState state = outputs[output - 1].State;
            if (BoxText.DescribeFault(state) is { } fault)
            {
                if (known.Add(output) && !isFirst) tripped(output, fault);
            }
            else if (state is PowerOutputState.On or PowerOutputState.Off) known.Remove(output); // without 12 V the box hides a fault
        }
    }

    /// <summary>The output that is not latched after the box has said OK to this command: a clear, or switching on.</summary>
    private static int? EndsFaultOf(string command)
    {
        int? number = CommandInfo.NumberOf(command);
        if (number is not (61 or 62)) return null;
        string[] parameters = CommandInfo.ParametersOf(command).Split(',');
        bool ends = number == 62 || (parameters.Length > 1 && parameters[1].Trim() == "1");
        return ends && int.TryParse(parameters[0], out int output) ? output : null;
    }
}
