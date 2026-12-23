// SPDX-License-Identifier: MIT

namespace UpBox.Protocol;

/// <summary>Commands for the whole box.</summary>
public static class BoxCommands
{
    private const int PowerOutputs = 4, DewChannels = 4;

    /// <summary>Halts everything that moves.</summary>
    public static Task<CommandResult> HaltAllAsync(this BoxSession session) => session.ExecuteAsync(":30#");

    /// <summary>Drops a Rig Profile load that is open. The settings that run now stay.</summary>
    public static Task<CommandResult> DropProfileLoadAsync(this BoxSession session) => session.ExecuteAsync(":56#");

    /// <summary>
    /// Clears the sticky error, and the latched faults of Power Outputs and Dew Channels. It asks the box for them,
    /// because the last status in the snapshot can be older than a fault. They stay off. Other faults are left alone,
    /// because clearing one can put power back on.
    /// </summary>
    /// <returns>The first result that is not done, otherwise the last one.</returns>
    public static async Task<CommandResult> ClearFaultsAsync(this BoxSession session)
    {
        Answer<BoxStatus> status = Answer<BoxStatus>.Of(await session.ExecuteAsync(Polls.Status.Command).ConfigureAwait(false), BoxStatus.Parse);
        if (status.Value == null) return status.Result;
        uint faults = (uint)status.Value.Faults;
        List<string> commands = [];
        for (int n = 1; n <= PowerOutputs; n++) if ((faults & ((uint)BoxFaults.PowerOutput1 << (n - 1))) != 0) commands.Add(":62," + n + "#");
        for (int n = 1; n <= DewChannels; n++) if ((faults & ((uint)BoxFaults.DewChannel1 << (n - 1))) != 0) commands.Add(":67," + n + "#");

        CommandResult result = await session.ClearStickyErrorAsync().ConfigureAwait(false);
        foreach (string command in commands)
        {
            CommandResult cleared = await session.ExecuteAsync(command).ConfigureAwait(false);
            if (result.IsDone) result = cleared;
        }

        return result;
    }
}
