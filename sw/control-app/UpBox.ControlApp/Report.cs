// SPDX-License-Identifier: GPL-3.0-or-later

using System.Reflection;
using System.Runtime.InteropServices;
using System.Text;
using UpBox.Protocol;

namespace UpBox.ControlApp;

/// <summary>
/// The text file for a bug report: identity, status, reset information, the active Rig Profile, all settings and the log. It only asks the box,
/// and changes nothing in it. What cannot be read is named in the file, so there is a report also of a box that is lost.
/// </summary>
public static class Report
{
    public static async Task<string> MakeAsync(BoxConnection connection, Log log)
    {
        IBoxSession? session = connection.Session; // the same to the end, also when the user connects to another box
        BoxSnapshot? now = session?.Snapshot;
        var text = new StringBuilder();
        text.AppendLine(ReportTexts.Title);
        text.AppendLine(ReportTexts.SavedBy(DateTime.Now, Version, RuntimeInformation.OSDescription.Trim() + " " + RuntimeInformation.OSArchitecture));
        text.AppendLine().AppendLine(ReportTexts.PersonalData);

        Section(text, ReportTexts.IdentitySection);
        if (now == null) text.AppendLine(ReportTexts.NoBox);
        else
        {
            if (now.Identity is { } box)
            {
                Row(text, StatusTexts.Model, box.Model);
                Row(text, StatusTexts.Firmware, box.Firmware);
                Row(text, StatusTexts.SerialNumber, box.Serial);
                Row(text, ReportTexts.Capabilities, ((uint)box.Capabilities).ToString("X") + " (" + box.Capabilities + ")");
            }

            Row(text, ReportTexts.Connection, now.IsConnected ? Texts.ConnectedOn(now.Address, now.Driver) : (now.Connection + ". " + now.Problem).Trim());
            Status(text, now);
            await ResetAsync(text, session!);
            await ProfileAsync(text, session!);
            await SettingsAsync(text, session!);
        }

        Section(text, ReportTexts.LogSection);
        text.AppendLine(ReportTexts.LogLines(Log.MaxLines));
        connection.LogState(); // a loss that this report has noticed is in its log too
        foreach (string line in log.Lines) text.AppendLine(line);
        return text.ToString();
    }

    /// <summary>With the commit, if the build knows it.</summary>
    private static string Version =>
        typeof(Report).Assembly.GetCustomAttribute<AssemblyInformationalVersionAttribute>()?.InformationalVersion ?? StatusTexts.NotKnown;

    private static void Status(StringBuilder text, BoxSnapshot now)
    {
        // after a loss the values are as old as the status, as on the status page
        Reading<BoxStatus>? reading = now.Get(Polls.Status);
        DateTimeOffset at = now.IsConnected || reading == null ? DateTimeOffset.UtcNow : reading.Time;

        Section(text, ReportTexts.StatusSection);
        Problem(text, !now.IsConnected && reading?.Value != null
            ? StatusTexts.LastValues(StatusTexts.ConnectionLost, StatusViewModel.TimeOf(reading)) : StatusViewModel.ProblemOf(now, Polls.Status, at));
        if (reading?.Value is { } status)
        {
            Rows(text, StatusViewModel.StateRows(status, null));
            Rows(text, StatusViewModel.FlagRows(status.Flags));
            text.AppendLine().AppendLine(status.Faults == 0 ? StatusTexts.NoFaults : StatusTexts.FaultSection + ":");
            Rows(text, StatusViewModel.FaultRows(status.Faults,
                StatusViewModel.ProblemOf(now, Polls.PowerOutputs, at) == "" ? now.Get(Polls.PowerOutputs)!.Value : null));
        }

        Section(text, StatusTexts.HousekeepingSection);
        Problem(text, StatusViewModel.HousekeepingProblemOf(now, at));
        if (now.Get(Polls.Housekeeping)?.Value is { } housekeeping) Rows(text, StatusViewModel.HousekeepingRows(housekeeping));
    }

    private static async Task ResetAsync(StringBuilder text, IBoxSession session)
    {
        Section(text, StatusTexts.ResetSection);
        if (!session.Snapshot.IsConnected)
        {
            text.AppendLine(ReportTexts.NotConnected);
            return;
        }

        Answer<ResetInfo> answer = await session.ReadResetInfoAsync();
        if (answer.Value != null) Rows(text, StatusViewModel.ResetRows(answer.Value));
        else text.AppendLine(answer.Result.Message);
    }

    /// <summary>In the words of the console. No setting has the name of the rig.</summary>
    private static async Task ProfileAsync(StringBuilder text, IBoxSession session)
    {
        const string question = ":57#";
        Section(text, ReportTexts.ProfileSection);
        if (!session.Snapshot.IsConnected)
        {
            text.AppendLine(ReportTexts.NotConnected);
            return;
        }

        CommandResult answer = await session.ExecuteAsync(question);
        if (answer.IsDone)
        {
            foreach (DecodedField field in CommandInfo.Decode(question, answer.Answer)) Row(text, field.Name, field.Value);
        }
        else text.AppendLine(answer.Outcome == CommandOutcome.Unknown ? ReportTexts.NotAnswered : answer.Message);
    }

    /// <summary>One question after the other, so that a stop of the user never waits behind more than one of them.</summary>
    private static async Task SettingsAsync(StringBuilder text, IBoxSession session)
    {
        Section(text, ReportTexts.SettingSection);
        if (!session.Snapshot.IsConnected)
        {
            text.AppendLine(ReportTexts.NotConnected);
            return;
        }

        Answer<IReadOnlyList<SettingInfo>> list = await session.Settings.ListAsync();
        if (list.Value == null)
        {
            text.AppendLine(Texts.CannotRead(list.Result.Message));
            return;
        }

        text.AppendLine(ReportTexts.SettingsAsStored);
        for (int i = 0; i < list.Value.Count; i++)
        {
            string key = list.Value[i].Key;
            Answer<string> value = await session.Settings.GetAsync(key);
            if (value.Value == null && !session.Snapshot.IsConnected)
            {
                text.AppendLine(ReportTexts.RestNotRead(list.Value.Count - i));
                return;
            }

            text.AppendLine(value.Value != null ? key + " = " + value.Value : value.Result.Message); // the message has the key
        }
    }

    private static void Section(StringBuilder text, string title) => text.AppendLine().AppendLine("== " + title + " ==");

    private static void Problem(StringBuilder text, string problem)
    {
        if (problem != "") text.AppendLine(problem);
    }

    private static void Row(StringBuilder text, string name, string value) => text.AppendLine(name + ": " + value);

    /// <summary>With the explanation where something is wrong, because that also has the reason of a fault.</summary>
    private static void Rows(StringBuilder text, IEnumerable<StatusRow> rows)
    {
        foreach (StatusRow row in rows)
        {
            text.AppendLine(row.Value == "" ? row.Name : row.Name + ": " + row.Value);
            if (row.Explanation != "" && row.Level != StatusLevel.Normal) text.AppendLine("    " + row.Explanation);
        }
    }
}
