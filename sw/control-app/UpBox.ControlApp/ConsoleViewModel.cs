// SPDX-License-Identifier: GPL-3.0-or-later

using System.Collections.Concurrent;
using System.Collections.ObjectModel;
using System.Globalization;
using Avalonia.Threading;
using CommunityToolkit.Mvvm.ComponentModel;
using CommunityToolkit.Mvvm.Input;
using UpBox.Protocol;

namespace UpBox.ControlApp;

/// <summary>One command and its answer in the list.</summary>
public sealed class TrafficLine(Traffic traffic)
{
    public bool IsPolling { get; } = traffic.Source == TrafficSource.Poll;

    public string Command { get; } = traffic.Command;

    public string Time { get; } = traffic.Time.ToLocalTime().ToString("HH:mm:ss.fff", CultureInfo.InvariantCulture);

    /// <summary>As it came, or that nothing came.</summary>
    public string Answer { get; } = traffic.Reply.Kind == ReplyKind.NoAnswer ? Texts.NoAnswer : traffic.Reply.Text + (traffic.Reply.IsAnswer ? "#" : "");

    public bool IsBad { get; } = traffic.Reply.Kind is not (ReplyKind.Value or ReplyKind.Ok);

    public string Title { get; } = CommandInfo.Find(traffic.Command)?.Name ?? Texts.UnknownCommand;

    public string Duration { get; } = Texts.AnsweredIn(traffic.Milliseconds, traffic.Reply.IsAnswer);

    public IReadOnlyList<DecodedField> Fields { get; } = traffic.Reply.Kind switch
    {
        ReplyKind.NoAnswer => [],
        ReplyKind.Garbage => [new(Texts.NotUnderstood, traffic.Reply.Text)],
        _ => CommandInfo.Decode(traffic.Command, traffic.Reply.Text),
    };

    /// <summary>The answer in words, in one line.</summary>
    public string Summary => string.Join(", ", Fields.Select(f => f.Name + ": " + f.Value));

    /// <summary>What a screen reader says for the row.</summary>
    public override string ToString() => Command + " " + Answer + " " + Summary;
}

/// <summary>Sends any command and shows all traffic with the box. It records also while the page is not open.</summary>
public sealed partial class ConsoleViewModel : Page
{
    /// <summary>For the polling and for the rest, so that the polling does not push out what matters.</summary>
    public const int MaxLines = 1000;

    private readonly BoxConnection connection;
    private readonly ConcurrentQueue<Traffic> arrived = new();
    private readonly List<TrafficLine> all = [];
    private readonly List<string> history = [];
    private readonly Dispatcher ui = Dispatcher.UIThread;
    private int position; // in the history; its length for the line that is being typed
    private string typed = "";
    private int takePosted;
    private BoxTarget? asked;
    private bool wasAway; // Problem is only that the box was not there

    public ConsoleViewModel(BoxConnection connection)
        : base("console", Texts.ConsolePage)
    {
        this.connection = connection;
        connection.Exchanged += traffic =>
        {
            arrived.Enqueue(traffic);
            if (Interlocked.Exchange(ref takePosted, 1) == 0) ui.Post(Take); // reading the settings gives hundreds at once
        };
        connection.Changed += () =>
        {
            if (Question != "" && connection.Target != asked) Cancel(); // the question was about another box
            if (wasAway && connection.Snapshot is { IsConnected: true }) (Problem, wasAway) = ("", false);
        };
    }

    /// <summary>What the user types: <c>:33#</c>, or only <c>33</c>.</summary>
    [ObservableProperty]
    public partial string Input { get; set; } = "";

    /// <summary>Name and parameters of the command that is being typed.</summary>
    [ObservableProperty]
    public partial string Hint { get; private set; } = Texts.ConsoleHint;

    /// <summary>Why a command was not sent or not confirmed. Empty for none.</summary>
    [ObservableProperty]
    public partial string Problem { get; private set; } = "";

    /// <summary>What a risky command does. Empty when nothing waits for an answer of the user.</summary>
    [ObservableProperty]
    public partial string Question { get; private set; } = "";

    /// <summary>The command that waits for the answer to <see cref="Question"/>.</summary>
    [ObservableProperty]
    public partial string Pending { get; private set; } = "";

    [ObservableProperty]
    public partial bool ShowPolling { get; set; }

    [ObservableProperty]
    public partial ObservableCollection<TrafficLine> Lines { get; private set; } = [];

    /// <summary>The one whose answer is shown in full.</summary>
    [ObservableProperty]
    public partial TrafficLine? Selected { get; set; }

    public override void Closed() => Cancel();

    /// <summary>"33", ":33" and "33#" are all <c>:33#</c>.</summary>
    public static string Complete(string input)
    {
        string c = input.Trim();
        return (c.StartsWith(':') ? "" : ":") + c + (c.EndsWith('#') ? "" : "#");
    }

    partial void OnInputChanged(string value)
    {
        CommandInfo? command = CommandInfo.Find(Complete(value ?? ""));
        Hint = command == null ? Texts.ConsoleHint : Texts.CommandHint(command);
    }

    partial void OnShowPollingChanged(bool value)
    {
        TrafficLine? selected = Selected;
        Lines = [.. all.Where(IsShown)];
        Selected = selected != null && IsShown(selected) ? selected : null;
    }

    public void Older()
    {
        if (position == 0) return;
        if (position == history.Count) typed = Input;
        Input = history[--position];
    }

    public void Newer()
    {
        if (position == history.Count) return;
        Input = ++position == history.Count ? typed : history[position];
    }

    [RelayCommand]
    private async Task SendAsync()
    {
        if (string.IsNullOrWhiteSpace(Input) || Question != "") return;
        string command = Complete(Input);
        if (Channel.WhyNotACommand(command) is { } why)
        {
            (Problem, wasAway) = (why, false); // the text stays, to correct it
            return;
        }

        if (connection.Snapshot?.Driver != null && CommandInfo.Find(command)?.Number == 54)
        {
            (Problem, wasAway) = (Texts.NoLoadByHand, false);
            return;
        }

        if (history.LastOrDefault() != command) history.Add(command);
        position = history.Count;
        (Input, typed, Problem) = ("", "", "");
        CommandRisk risk = CommandInfo.RiskOf(command);
        bool isSharedChange = connection.IsShared && CommandInfo.ChangesSettings(command);
        if ((risk == CommandRisk.None && !isSharedChange) || connection.Target == null) await SendAsync(command);
        else (asked, Pending, Question) = (connection.Target, command, isSharedChange ? Texts.SharedChange : !connection.IsShared ? Texts.Risk(risk)
            : Texts.Risk(risk) + " " + (risk == CommandRisk.Bootloader ? Texts.DisconnectOthers : Texts.SharedBox));
    }

    [RelayCommand]
    private async Task ConfirmAsync()
    {
        string command = Pending;
        if (Question == "") return;
        Cancel();
        await SendAsync(command);
    }

    [RelayCommand]
    private void Cancel() => (Question, Pending, asked) = ("", "", null);

    private async Task SendAsync(string command)
    {
        CommandResult result = await connection.ExecuteAsync(command);
        Problem = result.Outcome is CommandOutcome.NotSent or CommandOutcome.Unknown ? command + ": " + result.Message : "";
        wasAway = result.Outcome == CommandOutcome.NotSent && connection.Snapshot is not { IsConnected: true };
        if (result.Outcome == CommandOutcome.NotSent) return;
        Take(); // the exchange has arrived before the result
        Selected = Lines.LastOrDefault(l => !l.IsPolling && l.Command == command) ?? Selected;
    }

    private void Take()
    {
        Interlocked.Exchange(ref takePosted, 0); // first, so that nothing that comes from now on is forgotten
        while (arrived.TryDequeue(out Traffic? traffic))
        {
            var line = new TrafficLine(traffic);
            all.Add(line);
            if (IsShown(line)) Lines.Add(line);
            if (all.Count(l => l.IsPolling == line.IsPolling) <= MaxLines) continue;
            TrafficLine oldest = all.First(l => l.IsPolling == line.IsPolling);
            all.Remove(oldest);
            Lines.Remove(oldest);
        }
    }

    private bool IsShown(TrafficLine line) => ShowPolling || !line.IsPolling;
}
