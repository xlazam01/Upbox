// SPDX-License-Identifier: MIT

using System.Diagnostics;
using System.Net;
using System.Net.Sockets;

namespace UpBox.Protocol.Tests;

public class LinkTests
{
    [Theory]
    [InlineData("open")]
    [InlineData("write")]
    [InlineData("read")]
    [InlineData("close")]
    public void A_blocked_port_does_not_block_the_caller(string call)
    {
        var port = new FakeLink("BLOCKED-" + call) { BlockedCall = call };
        var waited = Stopwatch.StartNew();
        var channel = new Channel(new BoundedLink(port, 100, 100));

        void Use()
        {
            channel.Open();
            channel.Exchange(":33#", 100);
        }

        if (call == "close") Use();
        else Assert.Equal(LinkFault.Blocked, Assert.Throws<LinkException>(Use).Fault);
        channel.Dispose();
        Assert.True(waited.ElapsedMilliseconds < 2000, waited.Elapsed.ToString());

        // As long as the call hangs, the port is not tried again. Afterwards it is free, and closed.
        LinkException again = Assert.Throws<LinkException>(() => new BoundedLink(new FakeLink(port.Name), 100, 100).Open());
        Assert.Equal(LinkFault.Blocked, again.Fault);
        port.Unblock();
        Assert.True(SpinWait.SpinUntil(() => CanOpen(port.Name), 2000));
        Assert.False(port.IsOpen);
    }

    private static bool CanOpen(string name)
    {
        try
        {
            using var link = new BoundedLink(new FakeLink(name), 100, 100);
            link.Open();
            return true;
        }
        catch (LinkException)
        {
            return false;
        }
    }

    [Fact]
    public void A_port_that_does_not_exist_is_not_found()
    {
        using ILink link = Link.To(Path.DirectorySeparatorChar == '/' ? "/dev/upbox-no-such-port" : "COM0");

        Assert.Equal(LinkFault.NotFound, Assert.Throws<LinkException>(link.Open).Fault);
    }

    [Fact]
    public void The_reason_a_port_does_not_open_is_told_apart()
    {
        Assert.Equal(LinkFault.InUse, SerialLink.FaultOf(new UnauthorizedAccessException(), windows: true));
        Assert.Equal(LinkFault.NoPermission, Linux(13));
        Assert.Equal(LinkFault.InUse, Linux(16));
        Assert.Equal(LinkFault.NotFound, Linux(2));
        Assert.Equal(LinkFault.Broken, Linux(5));

        static LinkFault Linux(int errno) =>
            SerialLink.FaultOf(new UnauthorizedAccessException("", new IOException("", errno)), windows: false);
    }

    [Fact]
    public void Messages_do_not_contain_the_text_of_the_system()
    {
        var system = new InvalidOperationException("Port je zavřen.");
        var link = new SerialLink("COM0");

        LinkException lost = link.Broken(system), closed = link.CannotOpen(system);

        Assert.Equal("The connection on COM0 is lost.", lost.Message);
        Assert.Equal("COM0 cannot be opened (error 0x80131509).", closed.Message);
        Assert.Same(system, lost.InnerException);
        Assert.Same(system, closed.InnerException);
    }

    [Theory]
    [InlineData("tcp://")]
    [InlineData("tcp://127.0.0.1")]
    public void An_incomplete_address_is_refused(string address)
    {
        Assert.Throws<ArgumentException>(() => Link.To(address));
    }

    [Fact]
    public async Task Tcp_carries_bytes_both_ways_and_notices_a_hang_up()
    {
        var listener = new TcpListener(IPAddress.Loopback, 0);
        listener.Start();
        string address = "tcp://127.0.0.1:" + ((IPEndPoint)listener.LocalEndpoint).Port;
        using var channel = new Channel(Link.To(address));
        channel.Open();
        TcpClient box = listener.AcceptTcpClient();
        listener.Stop();

        // On a thread of its own: on a busy PC a pool thread can come later than the time-out below.
        Task answering = Task.Factory.StartNew(() =>
        {
            byte[] command = new byte[4];
            Assert.Equal(4, box.GetStream().Read(command, 0, 4));
            box.GetStream().Write(new[] { (byte)'O', (byte)'K', (byte)'#' }, 0, 3);
        }, CancellationToken.None, TaskCreationOptions.LongRunning, TaskScheduler.Default);
        Assert.Equal(ReplyKind.Ok, channel.Exchange(":25#", 2000).Kind);
        await answering;

        box.Dispose();
        Assert.Throws<LinkException>(() => channel.Exchange(":25#", 2000));
    }

    [Fact]
    public void A_tcp_port_where_nobody_listens_is_not_found()
    {
        // Bound but never listening: refuses, and nobody else is given the port. A stopped listener is not enough:
        // on .NET Framework a simulator that another test starts meanwhile inherits its socket and keeps it listening.
        using var reserved = new Socket(AddressFamily.InterNetwork, SocketType.Stream, ProtocolType.Tcp);
        reserved.Bind(new IPEndPoint(IPAddress.Loopback, 0));
        using ILink nobody = Link.To("tcp://127.0.0.1:" + ((IPEndPoint)reserved.LocalEndPoint!).Port);

        Assert.Equal(LinkFault.NotFound, Assert.Throws<LinkException>(nobody.Open).Fault);
    }
}
