// SPDX-License-Identifier: MIT

namespace UpBox.Protocol;

public enum ConnectionState
{
    /// <summary>Not wanted, or given up. <see cref="BoxSnapshot.Problem"/> says which.</summary>
    Disconnected,

    /// <summary>Looking for the box.</summary>
    Connecting,

    Connected,

    /// <summary>The box was connected, is lost, and is looked for again.</summary>
    Reconnecting,
}

/// <summary>Who else uses a box that is connected through the UpBox ASCOM Driver.</summary>
/// <param name="OtherDevices">Connected ASCOM devices of other programs. One program can have several.</param>
/// <param name="IsSetupOpen">The setup dialog of the driver is open. It changes nothing in the box, but keeps the port.</param>
public sealed record DriverUse(int OtherDevices, bool IsSetupOpen);

/// <summary>What is known about a box at one moment. It never changes; a session publishes a new one.</summary>
public sealed class BoxSnapshot
{
    internal static readonly IReadOnlyDictionary<string, Reading> NoReadings = new Dictionary<string, Reading>();
    private static readonly IReadOnlyDictionary<string, string> NothingSpoiled = new Dictionary<string, string>();

    internal BoxSnapshot(ConnectionState connection, string? address, BoxIdentity? identity, string? problem,
        IReadOnlyDictionary<string, Reading> readings, IReadOnlyDictionary<string, string>? spoiled = null)
    {
        Connection = connection;
        Address = address;
        Identity = identity;
        Problem = problem;
        Readings = readings;
        Spoiled = spoiled ?? NothingSpoiled;
    }

    public ConnectionState Connection { get; }

    public bool IsConnected => Connection == ConnectionState.Connected;

    /// <summary>The port in use, for display only: remember a box by <see cref="BoxIdentity.Serial"/> (HS-03).</summary>
    public string? Address { get; }

    /// <summary>The connected box, or the one that is lost.</summary>
    public BoxIdentity? Identity { get; }

    /// <summary>Why there is no connection, as a sentence for the user.</summary>
    public string? Problem { get; }

    /// <summary>Null if this program has opened the port itself.</summary>
    public DriverUse? Driver { get; internal init; }

    internal IReadOnlyDictionary<string, Reading> Readings { get; }

    /// <summary>By command, the last answers that could not be read.</summary>
    internal IReadOnlyDictionary<string, string> Spoiled { get; }

    /// <summary>
    /// The last answer to <paramref name="poll"/>, null before the first. After a connection loss it is an old one:
    /// look at <see cref="Reading.Time"/>.
    /// </summary>
    public Reading<T>? Get<T>(Poll<T> poll)
        where T : class
        => Readings.TryGetValue(poll.Command, out Reading? reading) ? (Reading<T>)reading : null;

    /// <summary>
    /// The last answer to <paramref name="poll"/> if this library could not read it, otherwise null.
    /// <see cref="Get{T}"/> then still has the one before, if there was one.
    /// </summary>
    public string? NotUnderstood(Poll poll) => Spoiled.TryGetValue(poll.Command, out string? answer) ? answer : null;

    /// <summary>The same apart from the times. Not after a new identification: the box may have started again.</summary>
    internal bool SameAs(BoxSnapshot other) =>
        Connection == other.Connection && Address == other.Address && ReferenceEquals(Identity, other.Identity) && Problem == other.Problem && Driver == other.Driver &&
        Spoiled.Count == other.Spoiled.Count && Spoiled.All(s => other.Spoiled.TryGetValue(s.Key, out string? o) && s.Value == o) &&
        Readings.Count == other.Readings.Count &&
        Readings.All(r => other.Readings.TryGetValue(r.Key, out Reading? o) && r.Value with { Time = o.Time } == o);
}
