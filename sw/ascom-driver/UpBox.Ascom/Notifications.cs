// SPDX-License-Identifier: GPL-3.0-or-later

using System.Drawing;
using System.Windows.Forms;

namespace UpBox.Ascom;

/// <summary>Shows the user a message that needs no answer and does not take the keyboard.</summary>
internal interface INotifier : IDisposable
{
    /// <summary>Must return at once.</summary>
    void Show(string title, string text);
}

/// <summary>
/// A Windows notification from an icon near the clock. Unlike the newer kind it needs no shortcut and no registration.
/// Windows decides how long it shows, and shows nothing if the user has switched notifications off. All calls must come
/// from one thread, which handles window messages.
/// </summary>
internal sealed class TrayIcon : INotifier
{
    private const int IgnoredByWindows = 5000;

    private readonly NotifyIcon icon = new() { Icon = SystemIcons.Warning, Text = "UpBox ASCOM Driver", Visible = true };

    public void Show(string title, string text) => icon.ShowBalloonTip(IgnoredByWindows, title, text, ToolTipIcon.Warning);

    public void Dispose() => icon.Dispose(); // or the icon stays until the mouse moves over it
}

/// <summary>
/// Gives a notifier a thread of its own with window messages, started by the first message. Nothing that goes wrong
/// there reaches the caller, because the box works without notifications too.
/// </summary>
/// <param name="create">Called on the new thread.</param>
internal sealed class NotifierThread(Func<INotifier> create) : INotifier
{
    private const int EndMs = 2000;

    private readonly object gate = new(); // everything below
    private readonly Queue<(string Title, string Text)> waiting = new();
    private Thread? thread;
    private SynchronizationContext? context; // null until the thread takes messages
    private bool disposed;

    private INotifier? notifier; // only the thread uses it

    public void Show(string title, string text)
    {
        lock (gate)
        {
            if (disposed) return;
            waiting.Enqueue((title, text));
            if (thread == null)
            {
                thread = new Thread(Run) { IsBackground = true, Name = "UpBox notifications" };
                thread.SetApartmentState(ApartmentState.STA);
                thread.Start();
            }
            else context?.Post(_ => ShowWaiting(), null);
        }
    }

    /// <summary>Takes the notifications away. It waits only a moment for Windows.</summary>
    public void Dispose()
    {
        Thread? running;
        lock (gate)
        {
            if (disposed) return;
            disposed = true;
            running = thread;
            context?.Post(_ => Application.ExitThread(), null);
        }

        running?.Join(EndMs);
    }

    private void Run()
    {
        try
        {
            Application.ThreadException += (_, e) => Failed(e.Exception); // otherwise Windows Forms opens a dialog
            using var messages = new WindowsFormsSynchronizationContext();
            notifier = create();
            using (notifier)
            {
                lock (gate)
                {
                    if (disposed) return;
                    context = messages;
                    messages.Post(_ => ShowWaiting(), null);
                }

                Application.Run();
            }
        }
        catch (Exception e) { Failed(e); }
        finally
        {
            lock (gate)
            {
                (thread, context) = (null, null); // the next message tries again
                waiting.Clear();
            }
        }
    }

    private void ShowWaiting()
    {
        while (true)
        {
            (string Title, string Text) next;
            lock (gate)
            {
                if (disposed || waiting.Count == 0) return;
                next = waiting.Dequeue();
            }

            try { notifier!.Show(next.Title, next.Text); }
            catch (Exception e) { Failed(e); }
        }
    }

    private static void Failed(Exception e) => Log.Write("Windows shows no notification: " + e.Message);
}
