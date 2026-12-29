// SPDX-License-Identifier: GPL-3.0-or-later

using System.Collections.Concurrent;
using System.Text;
using ASCOM.DeviceInterface;
using UpBox.Protocol;
using UpBox.Protocol.Tests;

namespace UpBox.Ascom.Tests;

/// <summary>
/// The rule of #514 with the real firmware in the simulator, directly and through the real classes of the driver, while a
/// Rig Profile is loaded. A link in front of the simulator writes down what reaches the box.
/// </summary>
public sealed class HaltSimulatorTests
{
    private const int LimitMs = 60000;

    /// <summary>While <paramref name="load"/> is closed, the box is busy with each setting of a load until the test goes on.</summary>
    private sealed class RecordingLink(ILink to, ConcurrentQueue<string> record, Steps load) : ILink
    {
        public string Name => to.Name;

        public void Open() => to.Open();

        public void Write(byte[] data)
        {
            string command = Encoding.ASCII.GetString(data);
            record.Enqueue(command);
            if (command.StartsWith(":52,")) load.Pass();
            to.Write(data);
        }

        public int Read(byte[] buffer, int timeoutMs) => to.Read(buffer, timeoutMs);

        public void Dispose() => to.Dispose();
    }

    private sealed class Steps
    {
        private readonly SemaphoreSlim arrived = new(0), go = new(0);
        private volatile bool isOpen;

        public void Pass()
        {
            if (isOpen) return;
            arrived.Release();
            go.Wait(LimitMs);
        }

        public void WaitForNext() => Assert.True(arrived.Wait(LimitMs));

        public void Next() => go.Release();

        public void Open()
        {
            isOpen = true;
            go.Release(1000);
        }
    }

    /// <param name="before">Called with the name of each action.</param>
    internal sealed class InProcess(Switch device, Action<string>? before = null) : IDriverDevice
    {
        public bool Connecting => device.Connecting;

        public void Connect() => device.Connect();

        public void Disconnect() => device.Disconnect();

        public string Action(string name, string parameters)
        {
            before?.Invoke(name);
            try { return device.Action(name, parameters); }
            catch (Exception e) { throw DriverCallException.Of(e); }
        }

        public void Dispose() => device.Dispose();
    }

    [SimulatorTheory]
    [InlineData(false)]
    [InlineData(true)]
    public async Task During_a_load_no_move_comes_after_the_last_halt_and_the_load_ends_well(bool throughDriver)
    {
        using var simulator = new Simulator();
        var record = new ConcurrentQueue<string>();
        var steps = new Steps();
        BoxSession Open()
        {
            var opened = new BoxSession(simulator.Address, null, () => [], _ => new RecordingLink(Link.To(simulator.Address), record, steps),
                new(CommandMs: LimitMs, SlowCommandMs: LimitMs, QueueMs: LimitMs));
            foreach (Poll poll in new Poll[] { Polls.Status, Polls.Housekeeping, Polls.PowerOutputs }) opened.Add(poll);
            return opened;
        }

        var shared = new SharedBox(_ => Open(), new FakeChosenBox(), LimitMs);
        using var nina = new Switch(shared);
        if (throughDriver) ((ISwitchV3)nina).Connected = true;
        using IBoxSession session = throughDriver ? new DriverSession(() => new InProcess(new Switch(shared)), null) : Open();
        session.Connect();
        Assert.True(SpinWait.SpinUntil(() => session.Snapshot.IsConnected, LimitMs));
        IReadOnlyList<SettingInfo> known = (await session.Settings.ListAsync()).Value!;
        var profile = RigProfile.Create("Halt", known, known.Where(s => s.Scope == SettingScope.RigProfile).ToDictionary(s => s.Key, s => s.Default));

        Task<RigProfileLoad> load = session.LoadProfileAsync(profile, known);
        var moves = new List<Task<CommandResult>>();
        var others = new List<Task<string>>();
        var halts = new List<Task<CommandResult>>();
        int counted = 0;
        for (int i = 1; i <= 10; i++)
        {
            steps.WaitForNext();
            string move = ":72,1," + i + "#", otherMove = ":72,2," + i + "#";
            moves.Add(session.ExecuteAsync(move));
            if (throughDriver)
            {
                int before = shared.Turn.Waiting;
                others.Add(Task.Factory.StartNew(() => nina.Action("UpBox:Raw", otherMove), CancellationToken.None, TaskCreationOptions.LongRunning, TaskScheduler.Default));
                Assert.True(SpinWait.SpinUntil(() => shared.Turn.Waiting > before, LimitMs));
            }

            counted = shared.Halts;
            halts.AddRange(Enumerable.Range(0, i).Select(_ => session.ExecuteAsync(":30#")));
            await Task.Delay(20); // the driver has the first of them now, or gets it later: both are right
            steps.Next();
        }

        // Otherwise the load could end, and the last move of the other program be sent, before the driver has a halt after it.
        if (throughDriver) Assert.True(SpinWait.SpinUntil(() => shared.Halts > counted, LimitMs));
        steps.Open();
        await Task.WhenAll([.. moves, .. halts, .. others]);
        Assert.All(halts, h => Assert.NotEqual(CommandOutcome.NotSent, h.Result.Outcome));
        CommandResult later = await session.ExecuteAsync(":72,1,99#");
        Assert.True((await load).IsDone, (await load).Message);

        string[] sent = [.. record];
        Assert.InRange(sent.Count(c => c == ":30#"), throughDriver ? 2 : 10, throughDriver ? 20 : 10); // 55 were asked for
        Assert.Equal([":72,1,99#"], sent.Where(c => c.StartsWith(":72")));
        Assert.True(Array.IndexOf(sent, ":72,1,99#") > Array.LastIndexOf(sent, ":30#"));
        Assert.NotEqual(CommandOutcome.NotSent, later.Outcome);
        Assert.All(moves, m => Assert.Contains("all motion was stopped after", m.Result.Message));
        Assert.All(others, o => Assert.Contains("all motion was stopped after", o.Result));
    }
}
