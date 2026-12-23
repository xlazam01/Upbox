// SPDX-License-Identifier: GPL-3.0-or-later

using UpBox.Protocol;

namespace UpBox.Ascom;

/// <summary>
/// The one connection to the box that all ASCOM objects of this process share. The first user opens it and the last
/// one closes the port. It is always the same box: the first one ever used is remembered by its serial (HS-03).
/// </summary>
/// <param name="open">Makes a session for a serial number, or for any box if that is empty.</param>
internal sealed class SharedBox(Func<string, BoxSession> open, IChosenBox chosen, int connectTimeoutMs = 10000)
{
    private readonly object gate = new();
    private BoxSession? session;
    private int users;

    public int ConnectTimeoutMs => connectTimeoutMs;

    /// <summary>The serial number of the remembered box, or empty.</summary>
    public string ChosenSerial => chosen.Serial;

    /// <summary>Starts connecting and returns at once.</summary>
    public BoxSession Acquire()
    {
        lock (gate)
        {
            if (session == null)
            {
                BoxSession opened = open(chosen.Serial);
                foreach (Poll poll in OutputSettings.Polls) opened.Add(poll);
                session = opened;
            }

            users++;
            session.Connect(); // again, if it had given up
            return session;
        }
    }

    public void Release()
    {
        lock (gate)
        {
            if (--users > 0) return;
            session?.Dispose();
            session = null;
        }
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

    /// <summary>The next box that is found becomes the remembered one. False, and no change, while the box is in use.</summary>
    public bool Forget()
    {
        lock (gate)
        {
            if (users > 0) return false;
            Log.Write("Forgot the box " + chosen.Serial);
            chosen.Serial = "";
            return true;
        }
    }
}
