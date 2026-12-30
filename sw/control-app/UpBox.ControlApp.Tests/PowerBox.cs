// SPDX-License-Identifier: GPL-3.0-or-later

using System.Collections.Concurrent;
using System.Globalization;
using UpBox.Protocol;

namespace UpBox.ControlApp.Tests;

/// <summary>
/// A box with an input and three Power Outputs that switches as PROTOCOL.md says. Everything that happens to it is a
/// method here, and all of them can be called while the app talks to it.
/// </summary>
public sealed class PowerBox : IDisposable
{
    private readonly object gate = new();
    private readonly bool[] on = [true, true, false], isProtected = [true, false, false];
    private readonly int[] fault = new int[3];
    private bool power = true, latch, safeMode, warning, mustIdentify;
    private int lastTrip;

    public PowerBox()
    {
        Box = new()
        {
            Answers =
            {
                [":65#"] = "D,2,0,0,0,0,64,0,0,0,0,", [":90#"] = "W,2,48,871,28", [":40#"] = "H,412,3301,,,0,0,312,405,0,0,0", [":88#"] = "A,0,0,0",
                [":51,po.1.name#"] = "", [":51,po.2.name#"] = "Camera", [":51,po.3.name#"] = "",
                [":51,po.1.retry#"] = "0", [":51,po.2.retry#"] = "0", [":51,po.3.retry#"] = "0",
                [":51,in.warn_ma#"] = "11000", [":51,in.trip_ma#"] = "11500",
            },
        };
        Box.Forgets = c => c is not ":25#" and not ":32#" && Volatile.Read(ref mustIdentify);
        Box.Swallows = c =>
        {
            Take(c);
            return IsMute(c);
        };
        lock (gate) Tell();
    }

    public ScriptedBox Box { get; }

    public string Address => Box.Address;

    public ConcurrentDictionary<string, string> Answers => Box.Answers;

    /// <summary>True for a command that is carried out without an answer.</summary>
    public Func<string, bool> IsMute { get; set; } = _ => false;

    /// <summary>What came to the box and was no question.</summary>
    public string[] Changes => [.. Box.Received.Where(c => !CommandInfo.IsQuestion(c))];

    /// <summary>What the output is to do as soon as it can.</summary>
    public bool IsOn(int output)
    {
        lock (gate) return on[output - 1];
    }

    public bool HasPower
    {
        get
        {
            lock (gate) return power && !latch;
        }
    }

    public bool HasFault(int output)
    {
        lock (gate) return fault[output - 1] != 0;
    }

    public void Dispose() => Box.Dispose();

    public void SetPower(bool isThere) => Do(() =>
    {
        if (!isThere) latch = false; // after 2 s, which is not what these tests are about
        power = isThere;
    });

    public void Trip(int output, PowerOutputState how) => Do(() =>
    {
        if (power && !latch && on[output - 1]) (fault[output - 1], on[output - 1]) = ((int)how, false);
    });

    /// <summary>The box switches an output on again by itself.</summary>
    public void Retry(int output) => Do(() =>
    {
        if (power && !latch && fault[output - 1] == 2) (fault[output - 1], on[output - 1]) = (0, true);
    });

    public void Latch(int trip) => Do(() => (latch, lastTrip) = (power, trip));

    public void Warn(bool isAbove) => Do(() => warning = isAbove);

    /// <summary>As with <c>:22#</c>: an output that is off stays off, and the app is told by ERR,16.</summary>
    public void Restart(bool intoSafeMode = false)
    {
        Do(() => safeMode = intoSafeMode);
        Volatile.Write(ref mustIdentify, true);
    }

    /// <summary>By another program, directly in the box.</summary>
    public void Protect(int output, bool isOn) => Do(() => isProtected[output - 1] = isOn);

    /// <summary>By another program, directly in the box.</summary>
    public void Switch(int output, bool isOn) => Do(() => on[output - 1] = isOn && power && !latch && fault[output - 1] == 0);

    private void Do(Action change)
    {
        lock (gate)
        {
            change();
            Tell();
        }
    }

    private void Take(string command)
    {
        if (command == ":32#") Volatile.Write(ref mustIdentify, false);
        if (Volatile.Read(ref mustIdentify)) return;
        string[] parts = command.Trim(':', '#').Split(',');
        if (parts[0] is not ("61" or "62" or "64")) return;
        lock (gate)
        {
            int n = parts.Length > 1 ? int.Parse(parts[1], CultureInfo.InvariantCulture) - 1 : 0;
            string answer = "OK";
            if (parts[0] == "64")
            {
                if (safeMode) answer = "ERR,19";
                else latch = false;
            }
            else if (parts[0] == "62")
            {
                fault[n] = 0;
            }
            else if (parts[2] == "1")
            {
                if (!power || latch) answer = "ERR,19";
                else if (fault[n] != 0) answer = "ERR,21";
                else on[n] = true;
            }
            else if (parts.Length < 4 && (safeMode ? n == 0 : isProtected[n])) answer = "ERR,18";
            else on[n] = false;
            Box.Answers[command] = answer;
            Tell();
        }
    }

    /// <summary>Under the gate.</summary>
    private void Tell()
    {
        bool hasPower = power && !latch;
        string outputs = "P,3", faults = "";
        uint bits = latch ? (uint)BoxFaults.Input : 0;
        for (int n = 0; n < 3; n++)
        {
            int state = fault[n] != 0 && hasPower ? fault[n] : !hasPower ? 4 : on[n] ? 1 : 0;
            outputs += "," + state + "," + (hasPower ? state == 1 ? "1250" : "0" : "");
            if (fault[n] != 0) bits |= 1u << n;
            Box.Answers[":51,po." + (n + 1) + ".protect#"] = (safeMode ? n == 0 : isProtected[n]) ? "1" : "0";
        }

        faults = bits.ToString("X", CultureInfo.InvariantCulture);
        BoxFlags flags = (hasPower && !safeMode ? BoxFlags.PowerPresent : 0) | (warning ? BoxFlags.InputWarning : 0) | (safeMode ? BoxFlags.SafeMode : 0);
        Box.Answers[":60#"] = outputs;
        Box.Answers[":33#"] = "S,1,0," + ((uint)flags).ToString("X", CultureInfo.InvariantCulture) + "," + faults;
        Box.Answers[":63#"] = "I," + (latch ? "2" : safeMode ? "" : power ? "1" : "0") + "," + (safeMode ? "," : (power ? "12080" : "0") + "," + (hasPower ? "2500" : "0")) +
            "," + (lastTrip == 0 ? "" : lastTrip.ToString(CultureInfo.InvariantCulture));
    }
}
