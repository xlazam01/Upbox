// SPDX-License-Identifier: MIT

using System.Net.Sockets;

namespace UpBox.Protocol;

/// <summary>A connection to the simulator at <c>tcp://host:port</c> (HS-15).</summary>
internal sealed class TcpLink : ILink
{
    private const int ConnectTimeoutMs = 3000;

    private readonly Uri address;
    private TcpClient? client;

    public TcpLink(string address)
    {
        Name = address;
        if (!Uri.TryCreate(address, UriKind.Absolute, out Uri? uri) || uri.Scheme != "tcp" || uri.Port <= 0 || uri.Host == "")
            throw new ArgumentException("\"" + address + "\" is not an address like tcp://127.0.0.1:8732.", nameof(address));
        this.address = uri;
    }

    public string Name { get; }

    public void Open()
    {
        var c = new TcpClient { NoDelay = true, SendTimeout = 500 };
        try
        {
            if (!c.ConnectAsync(address.DnsSafeHost, address.Port).Wait(ConnectTimeoutMs))
                throw new LinkException(LinkFault.NotFound, "Nothing answers at " + Name + ".");
        }
        catch (Exception e)
        {
            c.Dispose();
            if (e is LinkException) throw;
            throw new LinkException(LinkFault.NotFound, "Nothing answers at " + Name + ". Is the simulator running?", e);
        }

        client = c;
    }

    public void Write(byte[] data)
    {
        try { Opened().Send(data); }
        catch (SocketException e) { throw Broken(e); }
    }

    public int Read(byte[] buffer, int timeoutMs)
    {
        Socket s = Opened();
        try
        {
            if (!s.Poll(timeoutMs * 1000, SelectMode.SelectRead)) return 0;
            int n = s.Receive(buffer);
            return n > 0 ? n : throw Broken(null); // readable without data: the other side hung up
        }
        catch (SocketException e)
        {
            throw Broken(e);
        }
    }

    public void Dispose()
    {
        client?.Dispose();
        client = null;
    }

    private Socket Opened() => client?.Client ?? throw new LinkException(LinkFault.Broken, Name + " is not open.");

    private LinkException Broken(Exception? e) =>
        new(LinkFault.Broken, "The connection to " + Name + " is lost.", e);
}
