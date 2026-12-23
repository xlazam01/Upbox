// SPDX-License-Identifier: GPL-3.0-or-later

using UpBox.Protocol;

namespace UpBox.Ascom;

/// <summary>
/// Whether something is connected to a function of the box, from its settings (PROFILES section 4). Each method returns
/// null if so, and otherwise the reason for the user. They wait for the box.
/// </summary>
internal static class Fitted
{
    public static string? WhyNoFocuser1(BoxSession box) => WhyNoMotor(box, 1);

    public static string? WhyNoFocuser2(BoxSession box) => WhyNoMotor(box, 2) ?? Check(box, "mot.2.role", "0",
        "Stepper Channel 2 is set as a rotator (mot.2.role = 1), so there is no Focuser 2.");

    /// <summary>The rotator is on Stepper Channel 3, or on 2 if that has the role. The box never allows both.</summary>
    public static string? WhyNoRotator(BoxSession box)
    {
        if (Check(box, "mot.3.fitted", "1", "") is not { } not3)
        {
            return box.Snapshot.Get(Polls.Status)?.Value?.Flags.HasFlag(BoxFlags.ExtensionFitted) == true ? null
                : "The rotator is set on Stepper Channel 3 (mot.3.fitted = 1), but the box has no Extension Module.";
        }

        if (not3 != "") return not3;
        return WhyNoMotor(box, 2) ?? Check(box, "mot.2.role", "1",
            "Stepper Channel 2 is set as Focuser 2 (mot.2.role = 0), and Stepper Channel 3 as not fitted (mot.3.fitted = 0), so there is no rotator.");
    }

    public static string? WhyNoFlatPanel(BoxSession box) =>
        Check(box, "fp.fitted", "1", "The box is set to have no Flat Panel Cover (fp.fitted = 0).");

    private static string? WhyNoMotor(BoxSession box, int channel) => Check(box, "mot." + channel + ".fitted", "1",
        "The box is set to have no motor on Stepper Channel " + channel + " (mot." + channel + ".fitted = 0).");

    private static string? Check(BoxSession box, string key, string wanted, string otherwise)
    {
        Answer<string> answer = box.Settings.GetAsync(key).GetAwaiter().GetResult();
        return answer.Value == null ? "The box does not tell what is fitted. " + answer.Result.Message
            : answer.Value == wanted ? null : otherwise;
    }
}
