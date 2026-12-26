// SPDX-License-Identifier: MIT

namespace UpBox.Protocol;

/// <summary>
/// The connection of a program to one box, whichever way it goes: <see cref="BoxSession"/> opens the port itself,
/// <see cref="DriverSession"/> uses the box through the UpBox ASCOM Driver (ADR 0016). Nothing here waits for the box.
/// </summary>
public interface IBoxSession : IDisposable
{
    /// <summary>
    /// Something in <see cref="Snapshot"/> other than a time has changed. Raised on a thread of the library, one call at
    /// a time; quick changes can come as one. Return at once.
    /// </summary>
    event Action<BoxSnapshot>? Changed;

    /// <summary>Every command that went to the box, with its answer. Raised on a thread of the library: return at once.</summary>
    event Action<Traffic>? Exchanged;

    /// <summary>
    /// Settings may be other ones now, and not because of this session: read them again. Raised as
    /// <see cref="Exchanged"/> is. Never raised by a session that has the box for itself.
    /// </summary>
    event Action? SettingsChangedElsewhere;

    BoxSettings Settings { get; }

    /// <summary>The state now. Reading it never waits.</summary>
    BoxSnapshot Snapshot { get; }

    /// <summary>Repeats a query once a second from now on. Its answers are in <see cref="BoxSnapshot.Get{T}"/>.</summary>
    void Add(Poll poll);

    /// <summary>Starts looking for the box and returns at once. It goes on until <see cref="Disconnect"/>.</summary>
    void Connect();

    /// <summary>Lets go of the box and returns at once. Commands that still wait are not sent.</summary>
    void Disconnect();

    /// <summary>
    /// Sends one command, for example <c>:61,2,1#</c>, after those before it. The task always ends and never fails: the
    /// result says what happened. No command is ever sent twice.
    /// </summary>
    Task<CommandResult> ExecuteAsync(string command);

    /// <summary>For <see cref="BoxSettings.SetAsync"/>, which has checked that both are plain text.</summary>
    Task<SettingResult> SetSettingAsync(string key, string value);

    /// <summary>
    /// Loads a profile completely or not at all (PROTOCOL section 4). Settings that the box does not know are left out:
    /// ask the user before, see <see cref="RigProfile.Check"/>.
    /// </summary>
    /// <param name="known">The settings of this box, from <see cref="BoxSettings.ListAsync"/>.</param>
    Task<RigProfileLoad> LoadProfileAsync(RigProfile profile, IReadOnlyList<SettingInfo> known);
}
