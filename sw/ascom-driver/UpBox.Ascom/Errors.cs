// SPDX-License-Identifier: GPL-3.0-or-later

using ASCOM;
using UpBox.Protocol;

namespace UpBox.Ascom;

/// <summary>Box errors as ASCOM errors (#292).</summary>
internal static class Errors
{
    /// <param name="result">One that is not done.</param>
    /// <param name="problem">What the user reads.</param>
    public static DriverException Of(BoxSession session, CommandResult result, string problem) => result.ErrorCode switch
    {
        7 => new InvalidValueException(problem),
        8 or 9 or 12 or 17 or BoxError.Protected or 19 or 21 or 23 => new ASCOM.InvalidOperationException(problem),
        14 => new ValueNotSetException(problem),
        _ when !session.Snapshot.IsConnected => new NotConnectedException(problem),
        _ => new DriverException(problem),
    };
}

/// <summary>The class of ASCOM says "is not implemented in this driver" twice.</summary>
internal sealed class UnknownActionException(string name) : ActionNotImplementedException(name)
{
    public override string Message { get; } = "Action " + name + " is not implemented in this driver.";
}
