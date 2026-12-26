// SPDX-License-Identifier: MIT

using System.Text.RegularExpressions;

namespace UpBox.Protocol.Tests;

public sealed class InputReadingTests
{
    private static InputReading? Read(string answer) => ((Reading<InputReading>)Polls.Input.Read(Reply.Parse(answer), DateTimeOffset.UtcNow)).Value;

    [Fact]
    public void The_input_has_state_voltage_current_and_last_trip()
    {
        Assert.Equal(new(InputState.On, 12034, 1250, 11620), Read("I,1,12034,1250,11620"));
        Assert.Equal(new(InputState.On, 12034, 1250, null), Read("I,1,12034,1250,"));
        Assert.Equal(new(InputState.NoPower, null, null, null), Read("I,0,,,")); // the INA226 does not answer
        Assert.Equal(new(null, null, null, null), Read("I,,,,")); // safe mode
        Assert.Equal(new((InputState)9, 1, 2, 3), Read("I,9,1,2,3,4")); // of newer firmware
    }

    [Theory]
    [InlineData("I,1,12034,1250")]
    [InlineData("I,1,12.0,1250,")]
    [InlineData("P,1,12034,1250,")]
    public void Anything_else_is_not_understood(string answer) => Assert.False(Polls.Input.Understands(answer));

    [Fact]
    public void The_states_are_those_of_the_protocol()
    {
        string line = Assert.Single(ProtocolDocument.Section("5. Power and dew (60–69)").Split('\n'), l => l.StartsWith("- Input `state`", StringComparison.Ordinal));
        int[] documented = [.. Regex.Matches(line.Split('.')[0], @"[:,] (\d+) ").Cast<Match>().Select(m => int.Parse(m.Groups[1].Value))];

        Assert.Equal(documented.Select(n => (InputState)n), Enum.GetValues(typeof(InputState)).Cast<InputState>());
    }

    [SimulatorFact]
    public void The_simulator_measures_its_input()
    {
        using var simulator = new Simulator();
        using BoxSession session = BoxSession.ForSimulator(simulator.Address);
        session.Add(Polls.Input);
        session.Connect();
        Waiting.Until(() => session.Snapshot.IsConnected, () => session.Snapshot.Problem);
        Waiting.Until(() => session.Snapshot.Get(Polls.Input)?.Value is { State: InputState.On, Voltage: 12000, Current: > 1400 and < 1600 },
            () => session.Snapshot.Get(Polls.Input)?.Answer);

        simulator.Tell("12v 0");
        Waiting.Until(() => session.Snapshot.Get(Polls.Input)?.Value is { State: InputState.NoPower, Voltage: 0, Current: 0 },
            () => session.Snapshot.Get(Polls.Input)?.Answer);
    }
}
