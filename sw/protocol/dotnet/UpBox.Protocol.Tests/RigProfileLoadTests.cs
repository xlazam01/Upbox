// SPDX-License-Identifier: MIT

using System.Text;

namespace UpBox.Protocol.Tests;

public sealed class RigProfileLoadTests : IDisposable
{
    private static readonly SettingInfo[] Known =
    [
        new("box.name", SettingScope.Box, SettingType.Text, 0, 15, ""),
        new("dew.1.offset", SettingScope.RigProfile, SettingType.Integer, 0, 200, "30"),
        new("po.2.name", SettingScope.RigProfile, SettingType.Text, 0, 15, ""),
        new("po.3.name", SettingScope.RigProfile, SettingType.Text, 0, 15, ""),
    ];

    private readonly FakeBox box = new();
    private readonly BoxSession session;
    private readonly RigProfile profile = Profile("\"po.2.name\": \"Camera\", \"dew.1.offset\": 45, \"zz.new\": 5");
    private readonly string commit;

    public RigProfileLoadTests()
    {
        commit = ":55," + profile.Crc(Known) + "#";
        foreach (string command in new[] { ":54,Esprit 100,3#", ":52,dew.1.offset,45#", ":52,po.2.name,Camera#", commit, ":56#" }) box.Answers[command] = "OK";
        UsbPort port = new("COM5", 0x1209, 0x0001, FakeBox.Serial);
        session = new BoxSession(null, null, () => [port], box.Open, new(CommandMs: 300, SlowCommandMs: 300, RetryMs: 50));
        session.Connect();
        Assert.True(SpinWait.SpinUntil(() => session.Snapshot.IsConnected, 5000));
    }

    private string[] Sent => [.. box.Sent.Where(c => c.StartsWith(":5"))];

    public void Dispose() => session.Dispose();

    private static RigProfile Profile(string settings) => RigProfile.Parse(Encoding.UTF8.GetBytes(
        "{\"format\": \"upbox-profile\", \"format_version\": 1, \"name\": \"Esprit 100\", \"revision\": 3, \"notes\": \"\", \"settings\": {" + settings + "}, \"host\": {}}"));

    private void On(string command, Action act) => box.OnCommand = c =>
    {
        if (c == command) act();
    };

    [Fact]
    public async Task A_profile_goes_to_the_box_as_one_load_without_what_the_box_does_not_know()
    {
        Assert.Equal(new(CommandOutcome.Done, 0, null, ""), await session.LoadProfileAsync(profile, Known));
        Assert.Equal([":54,Esprit 100,3#", ":52,dew.1.offset,45#", ":52,po.2.name,Camera#", commit], Sent);
    }

    [Fact]
    public async Task A_value_out_of_range_sends_nothing()
    {
        RigProfileLoad load = await session.LoadProfileAsync(Profile("\"dew.1.offset\": 201, \"po.2.name\": 5"), Known);
        Assert.Equal((CommandOutcome.NotSent, "dew.1.offset"), (load.Outcome, load.KeyAtFault));
        Assert.Equal("dew.1.offset: 201 is not possible, only 0 to 200. po.2.name: must be a text.", load.Message);
        Assert.Empty(Sent);
    }

    [Fact]
    public async Task A_refused_begin_sends_no_setting()
    {
        box.Answers[":54,Esprit 100,3#"] = "ERR,8";
        RigProfileLoad load = await session.LoadProfileAsync(profile, Known);
        Assert.Equal(new(CommandOutcome.Refused, 8, null, BoxError.Describe(8)), load);
        Assert.Equal([":54,Esprit 100,3#"], Sent);
    }

    [Fact]
    public async Task A_refused_value_ends_the_load_and_is_named()
    {
        box.Answers[":52,dew.1.offset,45#"] = "ERR,7";
        box.Answers[":58#"] = "dew.1.offset";
        RigProfileLoad load = await session.LoadProfileAsync(profile, Known);
        Assert.Equal(new(CommandOutcome.Refused, 7, "dew.1.offset", "dew.1.offset: " + BoxError.Describe(7)), load);
        Assert.Equal([":54,Esprit 100,3#", ":52,dew.1.offset,45#", ":58#", ":56#"], Sent);
    }

    [Theory]
    [InlineData("ERR,20", "po.2.name", 20, "po.2.name")] // contradicts another setting
    [InlineData("ERR,20", "", 20, null)] // the CRC
    [InlineData("ERR,4", "", 4, null)]
    [InlineData("ERR,8", "", 8, null)]
    public async Task A_refused_end_drops_the_load(string answer, string named, int code, string? key)
    {
        box.Answers[commit] = answer;
        box.Answers[":58#"] = named;
        RigProfileLoad load = await session.LoadProfileAsync(profile, Known);
        Assert.Equal((CommandOutcome.Refused, code, key), (load.Outcome, load.ErrorCode, load.KeyAtFault));
        Assert.NotEqual("", load.Message);
        if (key != null) Assert.Contains(key, load.Message);
        Assert.Equal(":56#", Sent.Last());
    }

    /// <summary>The answer to the :55 is not a setting (#477).</summary>
    [Theory]
    [InlineData(true)]
    [InlineData(false)] // no answer to the :58
    public async Task A_refused_end_names_no_setting_if_the_box_could_not_name_one(bool isUnplugged)
    {
        box.Answers[commit] = "ERR,20";
        box.Answers[":58#"] = null;
        if (isUnplugged) On(":58#", box.Unplug);
        RigProfileLoad load = await session.LoadProfileAsync(profile, Known);
        Assert.Equal((CommandOutcome.Refused, 20, null), (load.Outcome, load.ErrorCode, load.KeyAtFault));
        Assert.StartsWith("The box refused the settings without naming one.", load.Message);
        Assert.DoesNotContain("ERR", load.Message);
    }

    [Fact]
    public async Task A_box_that_restarts_gets_no_setting_outside_the_load()
    {
        On(":52,dew.1.offset,45#", box.Restart); // answers ERR,16
        RigProfileLoad load = await session.LoadProfileAsync(profile, Known);
        Assert.Equal(CommandOutcome.Refused, load.Outcome);
        Assert.DoesNotContain(":52,po.2.name,Camera#", box.Sent); // it would change the running settings
        Assert.DoesNotContain(commit, box.Sent);
    }

    [Fact]
    public async Task A_restart_that_only_a_poll_notices_ends_the_load_too()
    {
        using var polling = new BoxSession(null, null, () => [new("COM5", 0x1209, 0x0001, FakeBox.Serial)], box.Open, new(CommandMs: 300, PollMs: 1));
        polling.Add(Polls.Status);
        polling.Connect();
        Assert.True(SpinWait.SpinUntil(() => polling.Snapshot.IsConnected, 5000));
        On(":54,Esprit 100,3#", () =>
        {
            Thread.Sleep(20); // so a poll is due right after it
            On(":33#", () =>
            {
                box.OnCommand = _ => { };
                box.Restart();
            });
        });
        RigProfileLoad load = await polling.LoadProfileAsync(profile, Known);
        Assert.Equal(CommandOutcome.NotSent, load.Outcome);
        Assert.DoesNotContain(box.Sent, c => c.StartsWith(":52") || c.StartsWith(":55"));
    }

    [Fact]
    public async Task Unplugging_before_the_end_is_not_a_load()
    {
        On(":52,po.2.name,Camera#", box.Unplug);
        RigProfileLoad load = await session.LoadProfileAsync(profile, Known);
        Assert.Equal((CommandOutcome.NotSent, null), (load.Outcome, load.KeyAtFault)); // the box keeps what it had
        Assert.NotEqual("", load.Message);
        Assert.DoesNotContain(commit, box.Sent);
    }

    [Fact]
    public async Task Unplugging_at_the_end_leaves_open_which_profile_the_box_has()
    {
        On(commit, box.Unplug);
        Assert.Equal(CommandOutcome.Unknown, (await session.LoadProfileAsync(profile, Known)).Outcome);
        Assert.Equal(1, box.Sent.Count(c => c == commit));
    }

    [Fact]
    public async Task An_end_without_an_answer_leaves_no_load_open()
    {
        box.Answers[commit] = null;
        Assert.Equal(CommandOutcome.Unknown, (await session.LoadProfileAsync(profile, Known)).Outcome);
        Assert.Equal(":56#", Sent.Last());
    }

    [Fact]
    public async Task A_load_that_cannot_be_dropped_is_told()
    {
        box.Answers[":52,dew.1.offset,45#"] = "ERR,7";
        box.Answers[":56#"] = "ERR,10";
        Assert.Contains("Disconnect", (await session.LoadProfileAsync(profile, Known)).Message);
    }

    [SimulatorFact]
    public async Task A_simulated_box_runs_with_the_loaded_profile()
    {
        using var simulator = new Simulator();
        using BoxSession real = BoxSession.ForSimulator(simulator.Address);
        real.Connect();
        Assert.True(SpinWait.SpinUntil(() => real.Snapshot.IsConnected, 5000));
        IReadOnlyList<SettingInfo> known = (await real.Settings.ListAsync()).Value!;

        Assert.Equal(new(CommandOutcome.Done, 0, null, ""), await real.LoadProfileAsync(profile, known));
        var loaded = new ActiveProfile("Esprit 100", 3, profile.Crc(known), IsModified: false, IsSaved: true);
        Assert.Equal(loaded, (await real.ReadActiveProfileAsync()).Value);

        RigProfileLoad load = await real.LoadProfileAsync(Profile("\"mot.1.hold_ma\": 300, \"mot.1.run_ma\": 200"), known);
        Assert.Equal((CommandOutcome.Refused, 20, "mot.1.hold_ma"), (load.Outcome, load.ErrorCode, load.KeyAtFault));
        load = await real.LoadProfileAsync(Profile("\"mot.1.usteps\": 3"), known); // within its limits, but not possible
        Assert.Equal((CommandOutcome.Refused, 7, "mot.1.usteps"), (load.Outcome, load.ErrorCode, load.KeyAtFault));
        Assert.Equal(loaded, (await real.ReadActiveProfileAsync()).Value);

        // nothing is open: this changes the running value
        Assert.True((await real.Settings.SetAsync("po.2.name", "Guider")).IsDone);
        Assert.Equal("Guider", (await real.Settings.GetAsync("po.2.name")).Value);
    }
}
