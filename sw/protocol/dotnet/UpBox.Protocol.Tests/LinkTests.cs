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
        const int LimitMs = 2000; // the calls that are not blocked must keep it too, also on a busy PC (#494)
        var port = new FakeLink("BLOCKED-" + call) { BlockedCall = call };
        var waited = Stopwatch.StartNew();
        var channel = new Channel(new BoundedLink(port, LimitMs, LimitMs));

        void Use()
        {
            channel.Open();
            channel.Exchange(":33#", 100);
        }

        if (call == "close") Use();
        else Assert.Equal(LinkFault.Blocked, Assert.Throws<LinkException>(Use).Fault);
        channel.Dispose();
        Assert.True(waited.ElapsedMilliseconds < Waiting.LimitMs, waited.Elapsed.ToString()); // the port itself never returns

        // As long as the call hangs, the port is not tried again. Afterwards it is free, and closed.
        LinkException again = Assert.Throws<LinkException>(() => new BoundedLink(new FakeLink(port.Name), 100, 100).Open());
        Assert.Equal(LinkFault.Blocked, again.Fault);
        port.Unblock();
        Waiting.Until(() => CanOpen(port.Name));
        Assert.False(port.IsOpen);
    }

    private static bool CanOpen(string name)
    {
        try
        {
            using var link = new BoundedLink(new FakeLink(name), Waiting.LimitMs, Waiting.LimitMs);
            link.Open();
            return true;
        }
        catch (LinkException)
        {
            return false;
        }
    }

    /// <summary>One sleep of Windows takes about 15 ms, and with it each question took 18 ms (#511).</summary>
    [Fact]
    public void An_answer_that_comes_at_once_is_not_slept_through()
    {
        var fastest = TimeSpan.MaxValue;
        for (int i = 0; i < 50; i++) // a busy PC can hold up some of them, but not all
        {
            int looks = 0;
            var waited = Stopwatch.StartNew();
            Assert.True(PortWait.ForData(() => ++looks < 5 ? 0 : 1, 1000));
            if (waited.Elapsed < fastest) fastest = waited.Elapsed;
        }

        Assert.True(fastest < TimeSpan.FromMilliseconds(1), fastest.ToString());
    }

    [Fact]
    public void Without_an_answer_the_port_is_looked_at_rarely_and_until_the_limit()
    {
        int late = 0;
        var waited = Stopwatch.StartNew();
        Assert.False(PortWait.ForData(() =>
        {
            if (waited.ElapsedMilliseconds > 20) late++;
            return 0;
        }, 300));
        Assert.True(waited.ElapsedMilliseconds >= 300);
        Assert.InRange(late, 1, 160); // it sleeps for 2 ms or more each time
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

        Task answering = Task.Run(() =>
        {
            byte[] command = new byte[4];
            Assert.Equal(4, box.GetStream().Read(command, 0, 4));
            box.GetStream().Write(new[] { (byte)'O', (byte)'K', (byte)'#' }, 0, 3);
        });
        Assert.Equal(ReplyKind.Ok, channel.Exchange(":25#", Waiting.LimitMs).Kind);
        await answering;

        box.Dispose();
        Assert.Throws<LinkException>(() => channel.Exchange(":25#", Waiting.LimitMs));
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
