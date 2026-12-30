// SPDX-License-Identifier: GPL-3.0-or-later

using System.Collections.Concurrent;
using UpBox.Protocol;

namespace UpBox.Ascom;

/// <summary>
/// The one connection to the box that all ASCOM objects of this process share. The first user opens it and the last
/// one closes the port. It is always the same box: the first one ever used is remembered by its serial (HS-03).
/// </summary>
/// <param name="open">Makes a session for a serial number, or for any box if that is empty.</param>
/// <param name="notifier">Tells the user when a fault switches an output off. Null for no notifications.</param>
/// <param name="clock">The time in ms for the age of the values of the Ambient Sensor. Only a test gives one of its own.</param>
internal sealed class SharedBox(Func<string, BoxSession> open, IChosenBox chosen, int connectTimeoutMs = 10000, INotifier? notifier = null,
    Func<long>? clock = null)
{
    private readonly object gate = new();
    private volatile BoxSession? session;
    private volatile AirHistory air = new(clock);
    private volatile DewLevels dew = new();
    private volatile OutputLocks locks = new();
    private volatile int users; // connected devices
    private volatile int watchers; // open setup dialogs

    public int ConnectTimeoutMs => connectTimeoutMs;

    /// <summary>The serial number of the remembered box, or empty.</summary>
    public string ChosenSerial => chosen.Serial;

    /// <summary>Whether a device of a program is connected or connecting.</summary>
    public bool IsUsed => users > 0;

    /// <summary>How many devices of all programs are connected or connecting.</summary>
    public int Users => users;

    /// <summary>Whether a setup dialog is open, which keeps the port too.</summary>
    public bool IsWatched => watchers > 0;

    /// <summary>What went to the box and came back, also over earlier connections of this process.</summary>
    public TrafficLog Traffic { get; } = new();

    /// <summary>When the box that is or was connected last gave the values of the Ambient Sensor.</summary>
    public AirHistory Air => air;

    /// <summary>The manual levels of the Dew Channels of the box that is or was connected last.</summary>
    public DewLevels Dew => dew;

    /// <summary>Which Power Outputs of the box that is or was connected last may be switched.</summary>
    public OutputLocks Locks => locks;

    /// <summary>Held while the commands of one program must not mix with those of another.</summary>
    public Turn Turn { get; } = new();

    /// <summary>What went wrong last with each question of a program that has got no value, for the log file.</summary>
    public ConcurrentDictionary<string, string> FailedQuestions { get; } = new();

    /// <summary>The state of the box, or null while nobody uses or watches it. Reading it never waits.</summary>
    public BoxSnapshot? Snapshot => session?.Snapshot;

    /// <summary>See <see cref="BoxSession.Halts"/>.</summary>
    public int Halts => session?.Halts ?? 0;

    /// <summary>Starts connecting and returns at once.</summary>
    public BoxSession Acquire()
    {
        lock (gate)
        {
            BoxSession opened = Open();
            users++;
            return opened;
        }
    }

    /// <summary>Connects for the setup dialog, which only looks and is not a program that uses the box.</summary>
    public void Watch()
    {
        lock (gate)
        {
            Open();
            watchers++;
        }
    }

    public void EndWatch()
    {
        lock (gate)
        {
            watchers--;
            CloseIfUnused();
        }
    }

    public void Release()
    {
        lock (gate)
        {
            users--;
            CloseIfUnused();
        }
    }

    private BoxSession Open()
    {
        BoxSession? opened = session;
        if (opened == null)
        {
            BoxSession made = opened = open(chosen.Serial);
            opened.Exchanged += Traffic.Add;
            opened.Exchanged += (air = new(clock)).Add; // the session can be for another box
            opened.Exchanged += (dew = new()).Add;
            opened.Exchanged += (locks = new()).Add; // before the next one, which asks it
            opened.Exchanged += new FaultWatch((output, fault) => Tell(made, output, fault)).Add;
            opened.Add(Polls.Status); // the locks need it
            foreach (Poll poll in OutputSettings.Polls.Concat(DewSettings.Polls).Concat(SwitchReading.Queries)) opened.Add(poll);
            session = opened;
        }

        opened.Connect(); // again, if it had given up, and at once if it waits to try again
        return opened;
    }

    /// <summary>Programs such as NINA write the reason only to their log, and see nothing at all if nobody clicked.</summary>
    private void Tell(BoxSession used, int output, string fault)
    {
        if (!IsUsed) return; // only the setup dialog is open, which shows the faults
        string text = Switch.DescribeTrip(used.Snapshot, locks, output, fault);
        Log.Write("Fault: " + text);
        notifier?.Show("UpBox", text);
    }

    private void CloseIfUnused()
    {
        if (users > 0 || watchers > 0) return;
        session?.Dispose();
        session = null;
    }

    /// <summary>Remembers the box of a session if there is none yet. A simulator is never remembered.</summary>
    /// <param name="now">A connected state of the session.</param>
    public void Remember(BoxSession used, BoxSnapshot now)
    {
        if (Link.IsTcp(now.Address!)) return;
        lock (gate)
        {
            string serial = now.Identity!.Serial;
            if (chosen.Serial == "")
            {
                chosen.Serial = serial;
                Log.Write("Remembered the box " + serial);
            }

            used.StayWith(serial);
        }
    }

    /// <summary>
    /// Remembers another box, or with an empty serial number the next one that a device connects to. False, and no
    /// change, while a program uses the box.
    /// </summary>
    public bool Choose(string serial)
    {
        lock (gate)
        {
            if (users > 0) return false;
            chosen.Serial = serial;
            Log.Write(serial == "" ? "Setup: use the first box found" : "Setup: use the box " + serial);
            session?.Dispose();
            session = null;
            if (watchers > 0) Open();
            return true;
        }
    }
}
