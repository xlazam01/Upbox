// SPDX-License-Identifier: GPL-3.0-or-later

namespace UpBox.ControlApp;

/// <summary>What the command line asks for.</summary>
/// <param name="Target">The box to connect to at the start, or null to let the user choose.</param>
/// <param name="Page">The key of the page to open with.</param>
/// <param name="DfuUtil">The dfu-util to use in place of the installed one.</param>
/// <param name="Problem">What is wrong with the command line, for the user. The rest is then empty.</param>
public sealed record Options(BoxTarget? Target = null, string? Page = null, string? Problem = null, string? DfuUtil = null)
{
    public static Options Parse(IReadOnlyList<string> args)
    {
        string? box = null, address = null, page = null, dfuUtil = null;
        for (int i = 0; i < args.Count; i += 2)
        {
            string? value = i + 1 < args.Count && !args[i + 1].StartsWith("--", StringComparison.Ordinal) ? args[i + 1] : null;
            if (args[i] is not ("--box" or "--address" or "--page" or "--dfu-util")) return new(Problem: Texts.UnknownOption(args[i]));
            if (string.IsNullOrWhiteSpace(value)) return new(Problem: Texts.OptionWithoutValue(args[i]));
            switch (args[i])
            {
                case "--box": box = value; break;
                case "--address": address = value; break;
                case "--dfu-util": dfuUtil = value; break;
                default: page = value; break;
            }
        }

        if (box != null && address != null) return new(Problem: Texts.BoxAndAddress);
        if (address != null && !IsTcp(address)) return new(Problem: Texts.BadAddress(address));
        return new(box != null ? BoxTarget.Usb(box) : address != null ? BoxTarget.Simulator(address) : null, page, DfuUtil: dfuUtil);
    }

    private static bool IsTcp(string address) =>
        Uri.TryCreate(address, UriKind.Absolute, out Uri? uri) && uri is { Scheme: "tcp", Port: > 0, PathAndQuery: "" or "/" } && uri.Host != "";
}
