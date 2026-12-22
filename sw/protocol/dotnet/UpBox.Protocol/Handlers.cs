// SPDX-License-Identifier: MIT

using System.Diagnostics;

namespace UpBox.Protocol;

/// <summary>
/// Calls event handlers from the library's own threads. An exception that leaves such a thread ends the whole
/// program, so a handler that throws is written to the trace, and the other handlers still run.
/// </summary>
internal static class Handlers
{
    public static void Raise<T>(Action<T>? handlers, T argument)
    {
        if (handlers == null) return;
        foreach (Action<T> handler in handlers.GetInvocationList().Cast<Action<T>>())
        {
            try { handler(argument); }
            catch (Exception e) { Trace.TraceError("UpBox: an event handler failed: " + e); }
        }
    }
}
