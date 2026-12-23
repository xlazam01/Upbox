// SPDX-License-Identifier: GPL-3.0-or-later

using UpBox.Protocol;

namespace UpBox.Ascom;

/// <summary>
/// The one connection to the box that all ASCOM objects of this process share. The first user opens it and the last
/// one closes the port.
/// </summary>
internal sealed class SharedBox(Func<BoxSession> open)
{
    private readonly object gate = new();
    private BoxSession? session;
    private int users;

    /// <summary>Starts connecting and returns at once.</summary>
    public BoxSession Acquire()
    {
        lock (gate)
        {
            if (session == null)
            {
                BoxSession opened = open();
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
}
