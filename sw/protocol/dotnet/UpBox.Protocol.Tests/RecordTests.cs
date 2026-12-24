// SPDX-License-Identifier: MIT

using System.Text.RegularExpressions;

namespace UpBox.Protocol.Tests;

public class RecordTests
{
    [Fact]
    public void Status_is_read_with_unknown_bits_and_extra_fields()
    {
        Assert.Equal(new BoxStatus(BoxState.Busy, 13, BoxFlags.PowerPresent | BoxFlags.SettingsNotSaved, BoxFaults.PowerOutput2 | BoxFaults.Servo),
            BoxStatus.Parse("S,2,13,41,20002"));
        Assert.Equal(new BoxStatus((BoxState)7, 0, (BoxFlags)0x80000000, 0), BoxStatus.Parse("S,7,0,80000000,0,new,fields"));
    }

    [Theory]
    [InlineData("S,1,0,1")]
    [InlineData("S,1,,1,0")]
    [InlineData("S,1,0,xyz,0")]
    [InlineData("H,1,0,1,0")]
    [InlineData("")]
    public void What_is_not_a_status_is_not_read(string answer) => Assert.Null(BoxStatus.Parse(answer));

    [Fact]
    public void Housekeeping_is_read_with_its_missing_values()
    {
        Assert.Equal(new Housekeeping(31.5, 3300, 120, HousekeepingWarnings.DriverHot | HousekeepingWarnings.InsideAirHot, -5.5, 45.2, 0, 120, null),
            Housekeeping.Parse("H,315,3300,,,120,12,-55,452,0,120,"));
        Assert.Equal(new Housekeeping(null, null, null, 0, null, null, null, null, null), Housekeeping.Parse("H,,,,,,0,,,,,"));
        Assert.Null(Housekeeping.Parse("H,315,3300,,,120"));
    }

    [Fact]
    public void Reset_information_and_the_sticky_error_are_read()
    {
        Assert.Equal(new ResetInfo(ResetCauses.Watchdog | ResetCauses.ResetPin, FirmwareStage.LoopCommands, true), ResetInfo.Parse("R,24,6,1"));
        Assert.Equal(5, StickyError.Parse("E,5")!.Code);
        Assert.Null(StickyError.Parse("OK"));
    }

    [Fact]
    public void The_active_profile_is_read()
    {
        Assert.Equal(new ActiveProfile("Esprit 100", 3, "7C1E09A4", false, true), ActiveProfile.Parse("F,Esprit 100,3,7C1E09A4,0,1"));
        Assert.Equal(new ActiveProfile(null, null, "7C1E09A4", true, false), ActiveProfile.Parse("F,,,7C1E09A4,1,0,new"));
        Assert.Null(ActiveProfile.Parse("F,Esprit 100,3,,0,1"));
        Assert.Null(ActiveProfile.Parse("F,Esprit 100,3"));
        Assert.Null(ActiveProfile.Parse(""));
    }

    [Fact]
    public void Every_flag_and_fault_of_the_protocol_has_a_name()
    {
        // | 0 | 12 V present … | | 0–3 | Power Output 1–4 … |
        string[][] rows = [.. ProtocolDocument.Section("Status (`:33#`)").Split('\n').Where(l => Regex.IsMatch(l, @"^\| *\d|^\| \|"))
            .Select(l => l.Split('|').Select(c => c.Trim()).ToArray())];
        int[] flags = [.. rows.SelectMany(r => Bits(r[1]))];
        int[] faults = [.. rows.SelectMany(r => Bits(r[4]))];

        Assert.Equal(Enumerable.Range(0, 10), flags.OrderBy(b => b));
        Assert.Equal(Enumerable.Range(0, 18), faults.OrderBy(b => b));
        string[] names = [.. flags.Select(b => Assert.Single(BoxText.Describe((BoxFlags)(1u << b)))),
            .. faults.Select(b => Assert.Single(BoxText.Describe((BoxFaults)(1u << b))))];
        Assert.DoesNotContain(names, n => n.StartsWith("Unknown", StringComparison.Ordinal));
        Assert.Equal(names.Length, names.Distinct().Count());
        Assert.Equal(["12 V present", "Unknown flag 31"], BoxText.Describe((BoxFlags)0x80000001));

        static IEnumerable<int> Bits(string cell)
        {
            int[] n = [.. Regex.Matches(cell, @"\d+").Cast<Match>().Select(m => int.Parse(m.Value))];
            return cell.Contains('–') ? Enumerable.Range(n[0], n[1] - n[0] + 1) : n;
        }
    }
}
