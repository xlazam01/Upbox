// SPDX-License-Identifier: MIT

using System.Diagnostics;

namespace UpBox.Protocol.Tests;

public class ChannelTests
{
    private const string Status = "S,1,0,1,0";
    private const string Identity = "UPBOX,BASE1,FW0.1.0,1,51AB00000001,0";

    private readonly FakeLink link = new();
    private readonly Channel channel;

    public ChannelTests()
    {
        channel = new Channel(link);
        channel.Open();
    }

    private static bool IsIdentity(string text) => text.StartsWith("UPBOX,", StringComparison.Ordinal);

    [Theory]
    [InlineData("S,1,0,1,0#", ReplyKind.Value, 0)]
    [InlineData("#", ReplyKind.Value, 0)]
    [InlineData("OK#", ReplyKind.Ok, 0)]
    [InlineData("ERR,17#", ReplyKind.Error, 17)]
    [InlineData("ERR,x#", ReplyKind.Garbage, 0)]
    [InlineData("\u00ff\u0001OK#", ReplyKind.Garbage, 0)]
    public void An_answer_is_a_value_ok_an_error_or_garbage(string bytes, ReplyKind kind, int code)
    {
        link.OnCommand = _ => link.Send(bytes);

        Reply reply = channel.Exchange(":33#", 1000);

        Assert.Equal((kind, code), (reply.Kind, reply.ErrorCode));
        Assert.Equal(kind == ReplyKind.Garbage, channel.OutOfStep);
    }

    [Fact]
    public void A_cut_answer_is_put_together()
    {
        link.OnCommand = _ => { link.Send("S,1"); link.Send(",0,1", 20); link.Send(",0#", 40); };

        Assert.Equal(Status, channel.Exchange(":33#", 1000).Text);
        Assert.False(channel.OutOfStep);
    }

    [Fact]
    public void Joined_answers_give_the_first_and_leave_the_channel_out_of_step()
    {
        link.OnCommand = _ => link.Send("S,1,0,1,0#OK#");

        Assert.Equal(Status, channel.Exchange(":33#", 1000).Text);
        Assert.True(channel.OutOfStep);
    }

    [Fact]
    public void Silence_ends_after_the_timeout()
    {
        var waited = Stopwatch.StartNew();

        Assert.Equal(ReplyKind.NoAnswer, channel.Exchange(":33#", 200).Kind);
        Assert.InRange(waited.ElapsedMilliseconds, 190, 1000);
        Assert.True(channel.OutOfStep);
        Assert.Single(link.Sent); // never repeated
    }

    [Fact]
    public void An_answer_without_its_end_is_garbage()
    {
        link.OnCommand = _ => link.Send("OK");

        Reply reply = channel.Exchange(":61,2,1#", 100);

        Assert.Equal((ReplyKind.Garbage, "OK"), (reply.Kind, reply.Text));
        Assert.True(channel.OutOfStep);
    }

    [Fact]
    public void Endless_noise_is_garbage_and_ends()
    {
        link.OnCommand = _ => { for (int i = 0; i < 20; i++) link.Send(new string('x', 200)); };

        Assert.Equal(ReplyKind.Garbage, channel.Exchange(":33#", 1000).Kind);
    }

    [Fact]
    public void A_late_answer_that_already_arrived_is_dropped()
    {
        channel.Exchange(":25#", 50);
        link.Send("OK#");
        link.OnCommand = _ => link.Send(Status + "#");

        Assert.Equal(Status, channel.Exchange(":33#", 1000).Text);
    }

    [Fact]
    public void Identify_steps_over_answers_that_are_still_on_their_way()
    {
        channel.Exchange(":25#", 50);
        link.OnCommand = _ => { link.Send("OK#" + Status + "#", 30); link.Send(Identity + "#", 60); };

        Assert.Equal(Identity, channel.Exchange(":32#", 1000, IsIdentity).Text);
        Assert.False(channel.OutOfStep);
    }

    [Fact]
    public void A_late_identify_answer_is_never_the_answer_to_something_else()
    {
        link.OnCommand = _ => { link.Send(Identity + "#", 10); link.Send(Status + "#", 30); };

        Assert.Equal(Status, channel.Exchange(":33#", 1000).Text);
    }

    [Fact]
    public void What_arrives_right_after_opening_is_dropped()
    {
        var used = new FakeLink();
        used.Send("H,300#", 60);
        using var second = new Channel(used);

        second.Open();
        used.OnCommand = _ => used.Send("OK#");

        Assert.Equal(ReplyKind.Ok, second.Exchange(":25#", 1000).Kind);
    }

    [Fact]
    public void Unplugging_is_reported_at_once()
    {
        link.OnCommand = _ => link.Unplug();

        var e = Assert.Throws<LinkException>(() => channel.Exchange(":33#", 5000));
        Assert.Equal(LinkFault.Broken, e.Fault);
    }

    [Theory]
    [InlineData("33")]
    [InlineData(":3#")]
    [InlineData(":ab#")]
    [InlineData(":25#:61,1,0#")]
    [InlineData(":52,box.name,Hütte#")]
    public void What_is_not_one_command_is_not_sent(string command)
    {
        Assert.Throws<ArgumentException>(() => channel.Exchange(command, 1000));
        Assert.Empty(link.Sent);
    }

    [Fact]
    public void A_command_has_at_most_62_characters()
    {
        link.OnCommand = _ => link.Send("OK#");

        Assert.Equal(ReplyKind.Ok, channel.Exchange(":" + "52" + new string('x', 60) + "#", 1000).Kind);
        Assert.Throws<ArgumentException>(() => channel.Exchange(":" + "52" + new string('x', 61) + "#", 1000));
    }
}
