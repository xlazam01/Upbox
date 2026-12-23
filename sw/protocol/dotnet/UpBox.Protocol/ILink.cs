// SPDX-License-Identifier: MIT

namespace UpBox.Protocol;

/// <summary>
/// A byte pipe to a box: a serial port or a TCP connection. Used by one thread at a time. A link that broke
/// stays broken; open a new one. Disposing closes it.
/// </summary>
public interface ILink : IDisposable
{
    /// <summary>The address as a user knows it, for example <c>COM5</c>.</summary>
    string Name { get; }

    /// <exception cref="LinkException">It cannot be opened; <see cref="LinkException.Fault"/> says why.</exception>
    void Open();

    /// <exception cref="LinkException">The link is broken.</exception>
    void Write(byte[] data);

    /// <summary>Waits up to <paramref name="timeoutMs"/> for data and returns how many bytes came, 0 for none.</summary>
    /// <exception cref="LinkException">The link is broken.</exception>
    int Read(byte[] buffer, int timeoutMs);
}

public enum LinkFault
{
    /// <summary>It was open and is gone: unplugged, reset, or closed by the other side.</summary>
    Broken,

    /// <summary>No such port, or nothing listens at the address.</summary>
    NotFound,

    /// <summary>Another program holds the port.</summary>
    InUse,

    /// <summary>The user may not open the port.</summary>
    NoPermission,

    /// <summary>The operating system does not return from a call on this port.</summary>
    Blocked,
}

/// <summary>The link does not work. An answer that does not come is not a link fault.</summary>
public sealed class LinkException(LinkFault fault, string message, Exception? inner = null)
    : IOException(message, inner)
{
    public LinkFault Fault { get; } = fault;
}

public static class Link
{
    private const string Tcp = "tcp://";

    /// <summary>A link to a serial port (<c>COM5</c>, <c>/dev/ttyACM0</c>) or to <c>tcp://host:port</c> (HS-15).</summary>
    public static ILink To(string address) => new BoundedLink(IsTcp(address) ? new TcpLink(address) : new SerialLink(address));

    public static bool IsTcp(string address) => address.StartsWith(Tcp, StringComparison.OrdinalIgnoreCase);
}
