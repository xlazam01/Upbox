// SPDX-License-Identifier: GPL-3.0-or-later

namespace UpBox.Ascom;

/// <summary>
/// Lets one after the other act, strictly in the order in which they came, whether they wait with or without a thread.
/// An "off" must never pass an "on" that came before it. SemaphoreSlim promises no order: its next one can be passed by
/// one that comes at the moment of a release.
/// </summary>
internal sealed class Turn
{
    private readonly Queue<TaskCompletionSource<bool>> waiting = new(); // also the lock
    private bool isTaken;

    /// <summary>For tests.</summary>
    internal int Waiting
    {
        get { lock (waiting) return waiting.Count; }
    }

    /// <summary>The place in the queue is taken before it returns.</summary>
    public Task WaitAsync()
    {
        lock (waiting)
        {
            if (!isTaken)
            {
                isTaken = true;
                return Task.CompletedTask;
            }

            var next = new TaskCompletionSource<bool>(TaskCreationOptions.RunContinuationsAsynchronously);
            waiting.Enqueue(next);
            return next.Task;
        }
    }

    public void Wait() => WaitAsync().GetAwaiter().GetResult();

    /// <summary>Hands the turn over to the next one that waits. It is never free in between.</summary>
    public void Release()
    {
        lock (waiting)
        {
            if (waiting.Count > 0) waiting.Dequeue().SetResult(true);
            else isTaken = false;
        }
    }
}
