// SPDX-License-Identifier: MIT

namespace UpBox.Protocol;

/// <summary>
/// One device of the UpBox ASCOM Driver, with the members that <see cref="DriverSession"/> uses. Any of them can throw a
/// <see cref="DriverCallException"/>. They are called from several threads, also at the same time.
/// </summary>
public interface IDriverDevice : IDisposable
{
    /// <summary>Throws the reason when connecting has failed.</summary>
    bool Connecting { get; }

    void Connect();

    /// <summary>The port is free when it returns, if no other program uses the box.</summary>
    void Disconnect();

    /// <summary>One of the actions in the README of the driver.</summary>
    string Action(string name, string parameters);
}

public enum DriverFailure
{
    /// <summary>The driver said no. It did not do what was asked.</summary>
    Refused,

    /// <summary>The driver has no connection to the box, so it did nothing.</summary>
    NotConnected,

    /// <summary>The driver did not start, has ended or cannot be understood. It may have done what was asked.</summary>
    Lost,
}

/// <param name="message">A sentence for the user.</param>
public sealed class DriverCallException(string message, DriverFailure failure, Exception? inner = null) : Exception(message, inner)
{
    private const int FirstAscomError = unchecked((int)0x80040400), LastAscomError = unchecked((int)0x80040FFF), NotConnected = unchecked((int)0x80040407);

    public DriverFailure Failure { get; } = failure;

    /// <summary>From what a call of a device throws, over COM or in the same process.</summary>
    public static DriverCallException Of(Exception e) => e.HResult switch
    {
        NotConnected => new(e.Message, DriverFailure.NotConnected, e),
        >= FirstAscomError and <= LastAscomError => new(e.Message, DriverFailure.Refused, e),

        // the text of Windows can be in its own language
        _ => new("The UpBox ASCOM Driver stopped answering (" + e.HResult.ToString("X8") + ").", DriverFailure.Lost, e),
    };
}
