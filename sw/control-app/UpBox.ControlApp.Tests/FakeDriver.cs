// SPDX-License-Identifier: GPL-3.0-or-later

using System.Collections.Concurrent;
using System.Runtime.InteropServices;
using System.Text.Json;
using UpBox.Protocol;

namespace UpBox.ControlApp.Tests;

/// <summary>
/// The UpBox ASCOM Driver without COM, as its README describes the actions: one connection to a box that several
/// programs share. The tests of the driver check the same session of the app with the real one.
/// </summary>
public sealed class FakeDriver(string address)
{
    private readonly object gate = new();
    private readonly ConcurrentQueue<(long Seq, Traffic Traffic)> log = new();
    private BoxSession? session;
    private int devices;
    private long seq;

    public volatile bool IsSetupOpen;

    /// <summary>A newer driver that asks the box more by itself.</summary>
    public Poll[] AlsoRepeats { get; init; } = [];

    public Func<string, BoxSession> OpenBox { get; init; } = BoxSession.ForSimulator;

    /// <summary>How often the app looks at the driver, in ms. It asks by itself half as often.</summary>
    public int LookMs { get; init; } = 500;

    /// <summary>What programs have sent with <c>UpBox:Raw</c>.</summary>
    public ConcurrentQueue<string> Raw { get; } = new();

    /// <summary>From now on the driver asks this by itself too.</summary>
    public void Repeat(Poll poll)
    {
        lock (gate) session!.Add(poll);
    }

    /// <summary>Connected devices of all programs.</summary>
    public int Devices
    {
        get
        {
            lock (gate) return devices;
        }
    }

    /// <summary>The way of the app to its box.</summary>
    public IBoxSession Open(BoxTarget target) => new DriverSession(() => new Device(this), null, new(PollMs: LookMs));

    /// <summary>Another program such as NINA.</summary>
    public Device Connect()
    {
        var device = new Device(this);
        device.Connect();
        Assert.True(SpinWait.SpinUntil(() => !device.Connecting, Protocol.Tests.Waiting.LimitMs));
        return device;
    }

    private void Use(int change)
    {
        lock (gate)
        {
            devices += change;
            if (devices > 0 && session == null)
            {
                session = OpenBox(address);
                session.Exchanged += t => log.Enqueue((Interlocked.Increment(ref seq), t));
                foreach (Poll poll in AlsoRepeats) session.Add(poll);
                session.Connect();
            }
            else if (devices == 0)
            {
                session?.Dispose();
                session = null;
            }
        }
    }

    public sealed class Device(FakeDriver driver) : IDriverDevice
    {
        private bool isUsed;

        public bool Connecting => driver.session?.Snapshot.IsConnected != true;

        public void Connect()
        {
            if (!isUsed) driver.Use(1);
            isUsed = true;
        }

        public void Disconnect()
        {
            if (isUsed) driver.Use(-1);
            isUsed = false;
        }

        public void Dispose() => Disconnect();

        public string Action(string name, string parameters)
        {
            if (name == "UpBox:Raw") driver.Raw.Enqueue(parameters);
            return JsonSerializer.Serialize(Answer(name, parameters));
        }

        private object Answer(string name, string parameters) => name switch
        {
            "UpBox:Snapshot" => Snapshot(),
            "UpBox:Log" => driver.log.Where(e => e.Seq > long.Parse(parameters)).Select(e => new
            {
                seq = e.Seq, time = e.Traffic.Time.UtcDateTime.ToString("o"), source = e.Traffic.Source.ToString(), command = e.Traffic.Command,
                kind = e.Traffic.Reply.Kind.ToString(), answer = e.Traffic.Reply.Text, milliseconds = e.Traffic.Milliseconds,
            }).ToArray(),
            "UpBox:HaltAll" => Send(":30#"),
            "UpBox:Raw" => CommandInfo.RiskOf(parameters) is CommandRisk.Bootloader or CommandRisk.ForcedOff || parameters.StartsWith(":54")
                ? new { outcome = "NotSent", answer = "", errorCode = 0, message = "The driver does not send this." } : Send(parameters),
            "UpBox:ForceOutputOff" => Send(":61," + parameters + ",0,F#"),
            "UpBox:SetSetting" => Set(parameters.Split(',')),
            "UpBox:RawSequence" => Sequence(parameters.Split('\n')),
            _ => throw new NotSupportedException(name),
        };

        private BoxSession Session => driver.session is { Snapshot.IsConnected: true } s && isUsed ? s
            : throw DriverCallException.Of(new COMException("The UpBox is not connected.", unchecked((int)0x80040407)));

        private object Snapshot()
        {
            BoxSnapshot? now = driver.session?.Snapshot;
            var readings = new Dictionary<string, object>();
            foreach ((string command, Reading r) in now?.Readings ?? new Dictionary<string, Reading>()) readings[command] = new { answer = r.Answer, time = r.Time.UtcDateTime.ToString("o") };

            return new
            {
                connection = (now?.Connection ?? ConnectionState.Disconnected).ToString(), address = now?.Address, problem = now?.Problem,
                identity = now?.Identity is { } i ? new { model = i.Model, firmware = i.Firmware, serial = i.Serial, capabilities = (uint)i.Capabilities } : null,
                readings, devices = driver.Devices, setupOpen = driver.IsSetupOpen, driverVersion = "0.1",
            };
        }

        private object Send(string command) => Of(Session.ExecuteAsync(command).GetAwaiter().GetResult());

        private static object Of(CommandResult r) => new { outcome = r.Outcome.ToString(), answer = r.Answer, errorCode = r.ErrorCode, message = r.Message };

        private object Set(string[] p)
        {
            SettingResult r = Session.Settings.SetAsync(p[0], p[1]).GetAwaiter().GetResult();
            return new { outcome = r.Outcome.ToString(), errorCode = r.ErrorCode, keyAtFault = r.KeyAtFault, message = r.Message };
        }

        private object Sequence(string[] commands)
        {
            BoxSession session = Session;
            List<object> results = [];
            foreach (string command in commands)
            {
                CommandResult result = session.ExecuteAsync(command).GetAwaiter().GetResult();
                results.Add(Of(result));
                if (result.IsDone) continue;
                session.ExecuteAsync(":56#").GetAwaiter().GetResult();
                break;
            }

            return results;
        }
    }
}
