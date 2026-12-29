// SPDX-License-Identifier: GPL-3.0-or-later

using System.Collections.Concurrent;
using ASCOM.DeviceInterface;
using UpBox.Protocol;
using UpBox.Protocol.Tests;

namespace UpBox.Ascom.Tests;

/// <summary>
/// The rule of #514 for three programs that halt and move in any order, one of them the Control App: no move that was
/// asked for before a halt reaches the box after the last <c>:30#</c>, a halt reaches the box or whoever asked for it is
/// told that it did not, and a move that is asked for after all halts is sent.
/// </summary>
public sealed class HaltOrdersTests
{
    private const int LimitMs = 60000; // only ends a test that hangs

    /// <summary>
    /// One letter for each step. A, B, C: a halt of the app, the second and the third program. a, b, c: a move of them.
    /// s: a sequence of the second one with a move in it. o, p: an output, by the app and the second program. [ and ]:
    /// the box is busy with its next command until then. x: it does not answer the next one. D, E: the app disconnects,
    /// or closes. R: it connects again. w: a few milliseconds.
    /// </summary>
    private const string Steps = "AAAABBBCCaaaabbbccssop[[]]]xDERRww";

    [Theory]
    [InlineData("p[AAaB]")] // the second halt of the app comes to the driver after that of the other program
    [InlineData("p[AAaC]")]
    [InlineData("p[AbAD]")] // the second halt of the app waits when it disconnects
    [InlineData("p[AbAE]")]
    [InlineData("p[AD]")]
    [InlineData("AE")]
    [InlineData("p[aBA]")]
    [InlineData("o[oaBAaB]")]
    [InlineData("p[AAaBDRa]")]
    [InlineData("xAxbAa")]
    public Task No_old_move_comes_after_the_last_halt(string steps) => Check(steps, 0);

    /// <summary>
    /// UPBOX_HALT_ORDERS=1-3000 runs others than the fixed set. The number of an order gives its steps, but not the
    /// moments at which the threads act, so repeat one that has failed.
    /// </summary>
    [Fact]
    public async Task In_no_random_order_an_old_move_comes_after_the_last_halt()
    {
        int[] range = [.. (Environment.GetEnvironmentVariable("UPBOX_HALT_ORDERS") ?? "1-60").Split('-').Select(int.Parse)];
        var failed = new List<string>();
        for (int seed = range[0]; seed <= range[1]; seed++)
        {
            var random = new Random(seed);
            string steps = "p[" + new string([.. Enumerable.Range(0, random.Next(3, 14)).Select(_ => Steps[random.Next(Steps.Length)])]);
            try { await Check(steps, seed); }
            catch (Exception e) { failed.Add(seed + " " + steps + ": " + e.Message); }
        }

        Assert.True(failed.Count == 0, failed.Count + " failed\n" + string.Join("\n", failed));
    }

    private sealed record Asked(string Who, string Command, int From, int Until, Task<string> Result, bool MustGo = false);

    private static async Task Check(string steps, int seed)
    {
        using var run = new Run(seed);
        foreach (char step in steps) run.Do(step);
        await run.End(steps);
    }

    private sealed class Run : IDisposable
    {
        private static readonly UsbPort Port = new("COM5", 0x1209, 0x0001, FakeBox.Serial);

        private readonly FakeBox fake = new();
        private readonly SharedBox shared;
        private readonly Switch second, third;
        private readonly ConcurrentQueue<(int At, string Command)> got = new(); // what the box has got
        private readonly List<Asked> halts = [], moves = [];
        private readonly List<Task> others = [];
        private readonly Random random;
        private readonly bool isRandom;
        private readonly object gate = new();
        private ManualResetEventSlim? hold, held;
        private bool isSilent;
        private (string Command, string? Answer)? silenced;
        private DriverSession app;
        private bool isAppOn;
        private volatile int looks;
        private int time, number;

        public Run(int seed)
        {
            (random, isRandom) = (new(seed), seed > 0);
            fake.Answers[":40#"] = "H,250,3300,,,0,0,,,0,0,0";
            fake.Answers[":60#"] = "P,3,1,,0,,0,";
            fake.Answers[":46#"] = "R,1,0,0";
            for (int n = 1; n <= 4; n++) (fake.Answers[$":51,po.{n}.name#"], fake.Answers[$":51,po.{n}.protect#"]) = ("", "0");
            foreach (string command in new[] { ":30#", ":61,2,1#", ":61,3,1#" }) fake.Answers[command] = "OK";
            fake.OnCommand = Got;
            shared = new(_ =>
            {
                var session = new BoxSession(null, null, () => [Port], fake.Open, new(CommandMs: 150, SlowCommandMs: 150, RetryMs: 20, MaxRetryMs: 50, PollMs: 20, QueueMs: LimitMs));
                foreach (Poll poll in new Poll[] { Polls.Status, Polls.Housekeeping, Polls.PowerOutputs }) session.Add(poll);
                return session;
            }, new FakeChosenBox());
            (second, third) = (new(shared), new(shared));
            ((ISwitchV3)second).Connected = ((ISwitchV3)third).Connected = true;
            app = Open();
        }

        private DriverSession Open()
        {
            var opened = new DriverSession(() => new HaltSimulatorTests.InProcess(new Switch(shared), name =>
            {
                if (name == "UpBox:Snapshot") looks++;
                else if (Next(3) == 0) Thread.Sleep(Next(3)); // on the way to the driver
            }), null, new(PollMs: 20, RetryMs: 20));
            opened.Connect();
            Until(() => opened.Snapshot.IsConnected);
            isAppOn = true;
            return opened;
        }

        private int Now => Interlocked.Increment(ref time);

        private int Next(int below)
        {
            lock (random) return random.Next(below);
        }

        private static void Until(Func<bool> condition) => Assert.True(SpinWait.SpinUntil(condition, LimitMs), "it hangs");

        private void Got(string command)
        {
            got.Enqueue((Now, command));
            ManualResetEventSlim? wait = null;
            lock (gate)
            {
                if (silenced is { } last) (fake.Answers[last.Command], silenced) = (last.Answer, null);
                if (command is ":32#" or ":25#") return;
                if (command.StartsWith(":72")) fake.Answers[command] = "OK";
                if (isSilent && fake.Answers.TryGetValue(command, out string? answer)) (silenced, fake.Answers[command], isSilent) = ((command, answer), null, false);
                if (held is { IsSet: false })
                {
                    wait = hold;
                    held.Set();
                }
            }

            wait?.Wait(LimitMs);
        }

        public void Do(char step)
        {
            switch (step)
            {
                case 'A': Halt("app"); break;
                case 'B': Halt("second"); break;
                case 'C': Halt("third"); break;
                case 'a': moves.Add(Ask("app", Move())); break;
                case 'b': moves.Add(Ask("second", Move())); break;
                case 'c': moves.Add(Ask("third", Move())); break;
                case 's': moves.Add(Ask("sequence", Move())); break;
                case 'o': Ask("app", ":61,2,1#"); break;
                case 'p': Ask("second", ":61,3,1#"); break;
                case 'x':
                    lock (gate) isSilent = true;
                    break;
                case '[':
                    if (hold != null) break;
                    ManualResetEventSlim arrived = new();
                    lock (gate) (hold, held) = (new(), arrived);
                    arrived.Wait(LimitMs); // a poll at the latest
                    break;
                case ']': LetGo(); break;
                case 'D' or 'E':
                    if (!isAppOn) break;
                    isAppOn = false;
                    app.Disconnect();
                    if (step == 'E') others.Add(Task.Factory.StartNew(app.Dispose, TaskCreationOptions.LongRunning));
                    break;
                case 'R':
                    if (isAppOn) break;
                    LetGo(); // it can connect only when the box answers
                    others.Add(Task.Factory.StartNew(app.Dispose, TaskCreationOptions.LongRunning));
                    app = Open();
                    break;
                case 'w': Thread.Sleep(Next(15)); break;
            }
        }

        private void LetGo()
        {
            lock (gate)
            {
                hold?.Set();
                (hold, held) = (null, null);
            }
        }

        /// <summary>Mostly the driver has it before the next step. A second one of the app does not get there while the first is on its way.</summary>
        private void Halt(string who)
        {
            int before = shared.Halts;
            halts.Add(Ask(who, ":30#"));
            if (!isRandom || Next(3) > 0) SpinWait.SpinUntil(() => shared.Halts > before, who == "app" ? 20 : 200);
        }

        private string Move() => ":72,1," + ++number + "#";

        private Asked Ask(string who, string command)
        {
            int from = Now;
            if (who == "app")
            {
                bool mustGo = isAppOn && app.Snapshot.IsConnected;
                Task<string> result = Text(app.ExecuteAsync(command));
                others.Add(result);
                return new(who, command, from, Now, result, mustGo);
            }

            // Both know how many halts there were when they asked. Without that nobody could say here when the driver got the call.
            string known = command.StartsWith(":72") ? "\n" + shared.Halts : "";
            Task<string> call = Task.Factory.StartNew(() => who switch
            {
                "sequence" => second.Action("UpBox:RawSequence", ":61,3,1#\n" + command + "\n:61,3,1#"),
                "second" => command == ":30#" ? second.Action("UpBox:HaltAll", "") : second.Action("UpBox:Raw", command + known),
                _ when command == ":30#" => ByString(command),
                _ => third.Action("UpBox:Raw", command + known),
            }, TaskCreationOptions.LongRunning);
            others.Add(call);
            return new(who, command, from, who == "sequence" ? int.MaxValue : Now, call, true);
        }

        private string ByString(string command)
        {
            try { return third.CommandString(command, true) == "OK" ? "\"Done\"" : ""; }
            catch (Exception e) { return e.Message; }
        }

        private static async Task<string> Text(Task<CommandResult> sending)
        {
            CommandResult result = await sending.ConfigureAwait(false);
            return "\"" + result.Outcome + "\" " + result.Message;
        }

        public async Task End(string steps)
        {
            LetGo();
            Task all = Task.WhenAll(others);
            Assert.True(await Task.WhenAny(all, Task.Delay(LimitMs)) == all, "it hangs");
            await all;
            Do('R');
            int seen = looks;
            Until(() => looks > seen + 2 && app.Snapshot.IsConnected); // now the app knows all halts
            Asked[] last = [Ask("app", Move()), Ask("second", Move())];
            foreach (Asked move in last)
            {
                Assert.DoesNotContain("motion was stopped", await move.Result);
                if ((await move.Result).Contains("\"Done\"")) Assert.Contains(got, g => g.Command == move.Command);
            }

            bool isLost = fake.Openings > 1;
            string story = steps + " sent " + string.Join(" ", got.Where(g => !CommandInfo.IsQuestion(g.Command)).Select(g => g.At + g.Command)) +
                " asked " + string.Join(" ", halts.Concat(moves).OrderBy(a => a.From).Select(a => a.From + a.Who + a.Command + a.Result.Result.Replace("\n", "").Replace("\r", "")));
            int lastHalt = got.Where(g => g.Command == ":30#").Select(g => g.At).DefaultIfEmpty(-1).Max();
            foreach (Asked halt in halts.Where(h => h.MustGo))
            {
                bool isDone = halt.Result.Result.Contains("\"Done\"");
                if (isDone) Assert.True(lastHalt > halt.From, "a halt did not reach the box but is Done: " + story);
                if (!isLost) Assert.False(halt.Result.Result.Contains("NotSent"), "a halt was not sent: " + story);
                foreach (Asked move in moves.Where(m => isDone && m.Until < halt.From))
                    Assert.False(got.Any(g => g.Command == move.Command && g.At > lastHalt), move.Command + " came after the last halt: " + story);
            }
        }

        public void Dispose()
        {
            LetGo();
            app.Dispose();
            second.Dispose();
            third.Dispose();
        }
    }
}
