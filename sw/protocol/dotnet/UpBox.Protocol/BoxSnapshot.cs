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

    /// <summary>The same apart from the times.</summary>
    internal bool SameAs(BoxSnapshot other) =>
        Connection == other.Connection && Address == other.Address && Identity == other.Identity && Problem == other.Problem &&
        Spoiled.Count == other.Spoiled.Count && Spoiled.All(s => other.Spoiled.TryGetValue(s.Key, out string? o) && s.Value == o) &&
        Readings.Count == other.Readings.Count &&
        Readings.All(r => other.Readings.TryGetValue(r.Key, out Reading? o) && r.Value with { Time = o.Time } == o);
}
