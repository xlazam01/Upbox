// SPDX-License-Identifier: MIT

using System.Text.RegularExpressions;

namespace UpBox.Protocol.Tests;

public class CommandInfoTests
{
    private static readonly string[] Sections =
    [
        "3. Common block (20–49)", "4. Settings and profiles (50–59)", "5. Power and dew (60–69)", "6. Motors, cover and fan (70–89)",
        "7. Environment (90–99)",
    ];

    /// <summary>An answer to every command that gives a value, and the fields a user must see.</summary>
    public static TheoryData<string, string, string[]> Answers => new()
    {
        { ":32#", "UPBOX,BASE1,FW0.1.0,1,51AB00000001,11", ["Model=BASE1", "Firmware=FW0.1.0", "Protocol version=1", "Serial number=51AB00000001", "Supports=power and dew; Rig Profiles"] },
        { ":33#", "S,1,0,1,0", ["State=idle", "Sticky error=none", "Flags=12 V present", "Faults=none"] },
        { ":33#", "S,2,5,41,20001", ["State=busy, something moves", "Sticky error=5: " + BoxError.Describe(5), "Flags=12 V present; Settings changed but not saved", "Faults=Power Output 1 (Host Output) switched off by a fault; Servo not answering or in error"] },
        { ":34#", "E,0", ["Sticky error=none"] },
        { ":33#", "S,1,0,1,800", ["State=idle", "Sticky error=none", "Flags=12 V present", "Faults=Light Output off: short, no panel, or the panel needs too much voltage"] },
        { ":34#", "E,13", ["Sticky error=13: " + BoxError.Describe(13)] },
        { ":40#", "H,412,3301,,,120,12,-15,455,0,120,", ["MCU temperature=41.2 °C", "MCU supply=3301 mV", "Hottest motor driver=120 °C or more", "Warnings=motor driver hot; inside air above its limit", "Inside air temperature=-1.5 °C", "Inside air humidity=45.5 %", "Motor driver 1=below 120 °C", "Motor driver 2=120 °C or more", "Motor driver 3=not available"] },
        { ":41,1#", "G,10,214,180,300", ["Threshold=10", "Last reading=214", "Lowest reading=180", "Highest reading=300"] },
        { ":46#", "R,24,6,1", ["Cause of the last start=reset pin; watchdog", "Firmware stopped in=loop: commands", "Safe mode=yes"] },
        { ":46#", "R,8,0,0", ["Cause of the last start=power-on", "Firmware stopped in=not known", "Safe mode=no"] },
        { ":50#", "N,97,3", ["Number of settings=97", "Schema=3"] },
        { ":51,po.2.name#", "Camera", ["po.2.name=Camera"] },
        { ":51,po.2.name#", "OK", ["po.2.name=OK"] }, // a name like any other
        { ":51 po.2.name#", "", ["po.2.name=empty"] },
        { ":53,4#", "mot.1.run_ma,P,i,50,1100,400", ["Key=mot.1.run_ma", "Belongs to=Rig Profile", "Type=whole number", "Minimum=50", "Maximum=1100", "Default=400"] },
        { ":53,5#", "box.name,B,t,0,15,", ["Key=box.name", "Belongs to=Box Settings", "Type=text", "Minimum=0", "Maximum=15", "Default=none"] },
        { ":57#", "F,Esprit 100,3,7C1E09A4,0,1", ["Rig Profile=Esprit 100", "Revision=3", "CRC of the running settings=7C1E09A4", "Changed since it was loaded=no", "Saved in the box=yes"] },
        { ":57#", "F,,,7C1E09A4,1,0", ["Rig Profile=none", "Revision=none", "CRC of the running settings=7C1E09A4", "Changed since it was loaded=yes", "Saved in the box=no"] },
        { ":58#", "", ["Setting at fault=none"] },
        { ":58#", "po.2.trip_ma", ["Setting at fault=po.2.trip_ma"] },
        { ":60#", "P,2,1,2310,4,", ["Number of Power Outputs=2", "Power Output 1, state=on", "Power Output 1, current=2310 mA", "Power Output 2, state=not available, no 12 V", "Power Output 2, current=not available"] },
        { ":63#", "I,1,13050,4120,", ["State=on", "Voltage=13050 mV", "Current=4120 mA", "Current at the last overcurrent=none"] },
        { ":65#", "D,1,1,2,46,620,64", ["Number of Dew Channels=1", "Dew Channel 1, state=on", "Dew Channel 1, mode=automatic", "Dew Channel 1, duty=46 %", "Dew Channel 1, current=620 mA", "Dew Channel 1, Dew Probe=6.4 °C"] },
        { ":65#", "D,2,1,1,30,580,,0,0,0,,,80,0", ["Number of Dew Channels=2", "Dew Channel 1, state=on", "Dew Channel 1, mode=manual", "Dew Channel 1, duty=30 %", "Dew Channel 1, current=580 mA", "Dew Channel 1, Dew Probe=not available", "Dew Channel 2, state=off", "Dew Channel 2, mode=off", "Dew Channel 2, duty=0 %", "Dew Channel 2, current=not available", "Dew Channel 2, Dew Probe=not available", "Dew Channel 1, manual level=80 %", "Dew Channel 2, manual level=0 %"] },
        { ":70,1#", "M,2,-14250,300,5", ["State=moving", "Position=-14250 steps", "Target=300 steps", "Flags=position not trusted; coils powered"] },
        { ":70,1#", "M,1,14250,,0", ["State=idle", "Position=14250 steps", "Target=none", "Flags=none"] },
        { ":80#", "C,3,2048,155,150,2,90,310", ["Cover=open", "Servo angle=2048", "Light, set=15.5 mA", "Light, actual=15.0 mA", "Light, state=dimmer than set", "Servo current=90 mA", "Servo temperature=31.0 °C"] },
        { ":80#", "C,0,,0,0,3,,", ["Cover=not present", "Servo angle=not available", "Light, set=0.0 mA", "Light, actual=0.0 mA", "Light, state=off: short, no panel, or the panel needs too much voltage", "Servo current=not available", "Servo temperature=not available"] },
        { ":87#", "V,0,0,0,", ["Servo test=none since the start", "Packets sent=0", "Packets answered=0", "Error in the last answer=no answer yet"] },
        { ":87#", "V,2,1000,1000,0", ["Servo test=done, every ping answered", "Packets sent=1000", "Packets answered=1000", "Error in the last answer=none"] },
        { ":87#", "V,3,13,10,24", ["Servo test=ended, three packets in a row not answered", "Packets sent=13", "Packets answered=10", "Error in the last answer=temperature; overload"] },
        { ":88#", "A,2,40,1800", ["State=running", "Duty=40 %", "Speed=1800 rpm"] },
        { ":90#", "W,2,48,870,28", ["Source=external sensor", "Temperature=4.8 °C", "Humidity=87.0 %", "Dew point=2.8 °C"] },
    };

    private static (string Number, string Row)[] Documented() =>
        [.. Sections.SelectMany(s => Regex.Matches(ProtocolDocument.Section(s), @"^\| (\d\d) \|(.*)$", RegexOptions.Multiline).Cast<Match>())
            .Select(m => (m.Groups[1].Value, m.Groups[2].Value))];

    [Fact]
    public void Every_command_of_the_protocol_is_known_by_name()
    {
        string[] documented = [.. Documented().Select(d => d.Number)];
        Assert.True(documented.Length >= 45, documented.Length + " commands found");
        Assert.Equal(documented.OrderBy(n => n, StringComparer.Ordinal), CommandInfo.All.Select(c => c.Number.ToString()).OrderBy(n => n, StringComparer.Ordinal));
        Assert.All(CommandInfo.All, c => Assert.NotEqual("", c.Name));
    }

    /// <summary>A command whose only answers are OK and an error needs no fields; all others must be in the test data.</summary>
    [Fact]
    public void Every_command_that_gives_a_value_has_an_answer_in_these_tests()
    {
        string[] withValue = [.. Documented().Where(d => !d.Row.Split('|').Reverse().Skip(1).First().TrimStart().StartsWith("`OK#`", StringComparison.Ordinal)
                && !d.Row.Contains("as `:71`")).Select(d => d.Number)];
        Assert.True(withValue.Length >= 17, string.Join(" ", withValue));
        Assert.Empty(withValue.Except(Answers.Select(a => ((string)a[0]).Substring(1, 2))));
    }

    [Theory]
    [MemberData(nameof(Answers))]
    public void An_answer_is_decoded_into_named_fields(string command, string answer, string[] fields) =>
        Assert.Equal(fields, CommandInfo.Decode(command, answer).Select(f => f.Name + "=" + f.Value));

    [Fact]
    public void Every_command_decodes_its_acceptance_and_every_error()
    {
        foreach (CommandInfo info in CommandInfo.All)
        {
            string command = ":" + info.Number + "#";
            foreach (int code in BoxError.Codes)
            {
                DecodedField error = Assert.Single(CommandInfo.Decode(command, "ERR," + code));
                Assert.Equal(("Error " + code, BoxError.Describe(code)), (error.Name, error.Value));
            }
        }

        Assert.Equal("accepted", Assert.Single(CommandInfo.Decode(":61,2,1#", "OK")).Value);
        Assert.Contains("not finished", Assert.Single(CommandInfo.Decode(":71,1,500#", "OK")).Value);
    }

    /// <summary>Fields are only appended within one protocol version, so a newer firmware must stay readable.</summary>
    [Fact]
    public void What_is_not_known_is_shown_and_not_hidden()
    {
        Assert.Contains(new DecodedField("Field 5", "77"), CommandInfo.Decode(":33#", "S,1,0,1,0,77"));
        Assert.Contains(new DecodedField("Field 4", "9"), CommandInfo.Decode(":60#", "P,1,1,500,9"));
        Assert.Contains(new DecodedField("Field 3", "51"), CommandInfo.Decode(":40#", "H,412,3301,51,,0,0,200,455,0,0,0"));
        Assert.Contains(new DecodedField("State", "unknown (8)"), CommandInfo.Decode(":33#", "S,8,0,1,0"));
        Assert.Contains(new DecodedField("State", "unknown (x)"), CommandInfo.Decode(":33#", "S,x,0,1,0"));
        Assert.Contains(new DecodedField("Flags", "unknown (zz)"), CommandInfo.Decode(":33#", "S,1,0,zz,0"));
        Assert.Contains(new DecodedField("Flags", "coils powered; unknown bit 6"), CommandInfo.Decode(":70,1#", "M,1,0,,44"));
        Assert.Contains(new DecodedField("Voltage", "unknown (many)"), CommandInfo.Decode(":63#", "I,1,many,0,"));

        // a record of another command, a command that is not in the protocol, a record that is too short
        Assert.Equal([new("Answer", "H,1,2")], CommandInfo.Decode(":33#", "H,1,2"));
        Assert.Equal([new("Answer", "X,1,2")], CommandInfo.Decode(":99#", "X,1,2"));
        Assert.Equal([new("State", "idle")], CommandInfo.Decode(":33#", "S,1"));
        Assert.Equal(1 + 2, CommandInfo.Decode(":60#", "P,2000000000,1,5").Count);
    }

    /// <summary>The manual levels follow the last channel (#345). Older firmware does not send them, newer may add more.</summary>
    [Theory]
    [InlineData(1)]
    [InlineData(2)]
    [InlineData(4)] // with an Extension Module
    public void The_manual_levels_of_the_Dew_Channels_are_named_when_they_are_there(int count)
    {
        string old = "D," + count + string.Concat(Enumerable.Repeat(",1,1,30,580,64", count));
        string levels = string.Concat(Enumerable.Range(1, count).Select(n => "," + (80 + n)));
        DecodedField[] before = [.. CommandInfo.Decode(":65#", old)];
        Assert.Equal(1 + 5 * count, before.Length);
        Assert.DoesNotContain(before, f => f.Name.Contains("manual level") || f.Name.StartsWith("Field ", StringComparison.Ordinal));

        DecodedField[] named = [.. Enumerable.Range(1, count).Select(n => new DecodedField("Dew Channel " + n + ", manual level", 80 + n + " %"))];
        Assert.Equal(before.Concat(named), CommandInfo.Decode(":65#", old + levels));
        Assert.Equal(before.Concat(named).Append(new("Field " + (2 + 6 * count), "7")), CommandInfo.Decode(":65#", old + levels + ",7"));
        Assert.Equal(before.Append(named[0]), CommandInfo.Decode(":65#", old + ",81")); // cut short
    }

    [Theory]
    [InlineData(":22#", CommandRisk.Reboot)]
    [InlineData(":22 #", CommandRisk.Reboot)]
    [InlineData(":31#", CommandRisk.Bootloader)]
    [InlineData(":31,#", CommandRisk.Bootloader)]
    [InlineData(":61,1,0,F#", CommandRisk.ForcedOff)]
    [InlineData(":611,0,F#", CommandRisk.ForcedOff)]
    [InlineData(":61 1,0,F#", CommandRisk.ForcedOff)]
    [InlineData(":61,1,0, f#", CommandRisk.ForcedOff)] // refused today, but not the place to rely on that
    [InlineData(":61,1,1,F#", CommandRisk.None)]
    [InlineData(":61,2,0#", CommandRisk.None)]
    [InlineData(":33#", CommandRisk.None)]
    [InlineData(":52,po.2.name,22#", CommandRisk.None)]
    [InlineData("nonsense", CommandRisk.None)]
    public void Commands_that_a_user_should_confirm(string command, CommandRisk risk) => Assert.Equal(risk, CommandInfo.RiskOf(command));

    [Theory]
    [InlineData(":24#", true)]
    [InlineData(":52,po.2.name,Camera#", true)]
    [InlineData(":54,Esprit 100,1#", true)]
    [InlineData(":55,1234ABCD#", true)]
    [InlineData(":85,0#", true)] // stores the ends of the cover, fp.closed and fp.open
    [InlineData(":23#", false)] // keeps what runs already
    [InlineData(":51,po.2.name#", false)]
    [InlineData(":61,2,0#", false)]
    [InlineData("nonsense", false)]
    public void Commands_that_change_the_settings_of_all_programs(string command, bool changes) => Assert.Equal(changes, CommandInfo.ChangesSettings(command));

    /// <summary>By what PROTOCOL says the answer is: a question gives a value, everything else OK.</summary>
    [Fact]
    public void Only_questions_count_as_questions()
    {
        int[] questions = [25, 32, 33, 34, 40, 41, 46, 50, 51, 53, 57, 58, 60, 63, 65, 70, 80, 87, 88, 90];
        Assert.Equal(questions, CommandInfo.All.Where(c => CommandInfo.IsQuestion(":" + c.Number + "#")).Select(c => c.Number));
        Assert.False(CommandInfo.IsQuestion(":34,0#"));
        Assert.False(CommandInfo.IsQuestion(":87,1000#"));
        Assert.False(CommandInfo.IsQuestion(":871#"));
        Assert.False(CommandInfo.IsQuestion(":99#"));
        Assert.False(CommandInfo.IsQuestion("33"));
    }

    [Theory]
    [InlineData(":61,2,1#", "2,1")]
    [InlineData(":612,1#", "2,1")]
    [InlineData(":61 2,1#", "2,1")]
    [InlineData(":33#", "")]
    public void Parameters_start_like_in_the_firmware(string command, string parameters) => Assert.Equal(parameters, CommandInfo.ParametersOf(command));
}
