// SPDX-License-Identifier: MIT

namespace UpBox.Protocol.Tests;

public sealed class BoxSettingsTests : IDisposable
{
    private readonly FakeBox box = new();
    private readonly BoxSession session;

    public BoxSettingsTests()
    {
        // a firmware of its own for each test, because the list is remembered per firmware
        box.Identity = "UPBOX,BASE1,FW" + Guid.NewGuid().ToString("N") + ",1," + FakeBox.Serial + ",1F";
        box.Answers[":50#"] = "N,2,1";
        box.Answers[":53,0#"] = "box.name,B,t,0,15,";
        box.Answers[":53,1#"] = "warp.9.drive,X,q,-5,,engage,new field";
        session = Connect();
    }

    public void Dispose() => session.Dispose();

    private BoxSession Connect()
    {
        UsbPort port = new("COM5", 0x1209, 0x0001, FakeBox.Serial);
        var s = new BoxSession(null, null, () => [port], box.Open, new(CommandMs: 300, RetryMs: 50));
        s.Connect();
        Assert.True(SpinWait.SpinUntil(() => s.Snapshot.IsConnected, 5000));
        return s;
    }

    [Fact]
    public async Task The_list_comes_from_the_box_and_is_read_once_per_firmware()
    {
        SettingInfo[] expected =
        [
            new("box.name", SettingScope.Box, SettingType.Text, 0, 15, ""),
            new("warp.9.drive", SettingScope.Unknown, SettingType.Unknown, -5, null, "engage"),
        ];
        Assert.Equal(expected, (await session.Settings.ListAsync()).Value);
        Assert.Equal(expected, (await session.Settings.ListAsync()).Value);
        Assert.Equal(1, box.Sent.Count(c => c == ":53,0#"));

        using BoxSession second = Connect();
        Assert.Equal(expected, (await second.Settings.ListAsync()).Value);
        Assert.Equal(1, box.Sent.Count(c => c == ":53,0#"));
    }

    [Fact]
    public async Task Another_firmware_has_its_own_list()
    {
        await session.Settings.ListAsync();
        box.Identity = "UPBOX,BASE1,FW" + Guid.NewGuid().ToString("N") + ",1," + FakeBox.Serial + ",1F";
        box.Answers[":53,1#"] = "zoom.level,P,i,1,9,1";

        using BoxSession updated = Connect();
        Assert.Equal("zoom.level", (await updated.Settings.ListAsync()).Value![1].Key);
    }

    [Fact]
    public async Task A_list_that_breaks_off_is_not_kept()
    {
        box.Answers[":53,1#"] = "nonsense";
        Answer<IReadOnlyList<SettingInfo>> broken = await session.Settings.ListAsync();
        Assert.Null(broken.Value);
        Assert.NotEqual("", broken.Result.Message);

        box.Answers[":53,1#"] = "zoom.level,P,i,1,9,1";
        Assert.Equal(2, (await session.Settings.ListAsync()).Value!.Count);
    }

    [Fact]
    public async Task A_setting_the_library_has_never_seen_is_read_and_written()
    {
        box.Answers[":51,warp.9.drive#"] = "engage";
        box.Answers[":52,warp.9.drive,full stop#"] = "OK";

        Assert.Equal("engage", (await session.Settings.GetAsync("warp.9.drive")).Value);
        Assert.True((await session.Settings.SetAsync("warp.9.drive", "full stop")).IsDone);
    }

    [Theory]
    [InlineData("OK")]
    [InlineData("")]
    public async Task A_name_may_be_anything(string name)
    {
        box.Answers[":51,box.name#"] = name;

        Assert.Equal(name, (await session.Settings.GetAsync("box.name")).Value);
    }

    [Theory]
    [InlineData("ERR,7", "mot.1.hold_ma", "mot.1.hold_ma")]
    [InlineData("ERR,7", "", "mot.1.hold_ma")] // an unknown key: the box names none
    [InlineData("ERR,22", "mot.1.run_ma", "mot.1.run_ma")]
    [InlineData("ERR,8", "old.key", null)] // not about the value
    public async Task A_refused_value_names_its_key(string answer, string named, string? expected)
    {
        box.Answers[":52,mot.1.hold_ma,900#"] = answer;
        box.Answers[":58#"] = named;

        SettingResult result = await session.Settings.SetAsync("mot.1.hold_ma", "900");

        Assert.Equal((CommandOutcome.Refused, expected), (result.Outcome, result.KeyAtFault));
        Assert.StartsWith("mot.1.hold_ma: ", result.Message);
        if (expected != null) Assert.Contains(expected, result.Message);
    }

    [Fact]
    public async Task A_refused_value_names_its_own_key_when_the_link_breaks_at_the_question()
    {
        box.Answers[":52,mot.1.hold_ma,900#"] = "ERR,7";
        box.OnCommand = c =>
        {
            if (c == ":58#") box.Unplug();
        };
        SettingResult result = await session.Settings.SetAsync("mot.1.hold_ma", "900");
        Assert.Equal((CommandOutcome.Refused, 7, "mot.1.hold_ma"), (result.Outcome, result.ErrorCode, result.KeyAtFault));
        Assert.DoesNotContain("ERR", result.Message);
    }

    [Theory]
    [InlineData("box.name", "Shed,1")]
    [InlineData("box.name", "Hütte")]
    [InlineData("box.name", "1#:61,1,0,F")]
    [InlineData("box.name", "far too long for one command of sixty-two characters")]
    public async Task What_does_not_fit_a_command_is_not_sent(string key, string value)
    {
        int before = box.Sent.Length;

        SettingResult result = await session.Settings.SetAsync(key, value);

        Assert.Equal(CommandOutcome.NotSent, result.Outcome);
        Assert.StartsWith("box.name: ", result.Message);
        Assert.Equal(before, box.Sent.Length);
    }
}
