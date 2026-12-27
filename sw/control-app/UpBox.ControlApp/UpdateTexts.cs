// SPDX-License-Identifier: GPL-3.0-or-later

using UpBox.Protocol;

namespace UpBox.ControlApp;

/// <summary>The texts of the page for the firmware update.</summary>
public static class UpdateTexts
{
    public const string Page = "Firmware";
    public const string Introduction = "Writes a firmware file (.bin) to the connected box and checks that the box runs with it.";
    public const string ChooseFile = "Choose file";
    public const string FileType = "Firmware";
    public const string NoFile = "No file chosen.";
    public const string FileFits = "This file is firmware for this box. Its version is not known before the update.";
    public const string FileNotChecked = "The file is checked as soon as a box is connected.";
    public const string CannotRead = "The file could not be read.";
    public const string NoDialog = "The window to choose a file could not be opened.";
    public const string Update = "Update firmware";
    public const string UpdateNow = "Update now";
    public const string TryAgain = "Try again";

    public const string NeedsABox = "Connect to the box on the page Boxes.";
    public const string NotASimulator = "A simulator has no firmware that can be updated.";

    public const string Hub = "An update through a USB hub that is powered by this box can fail, because the hub can lose its power. Connect the box directly to the computer.";
    public const string IsDirect = "The USB cable goes directly to this computer, not through a hub that this box powers.";

    public const string WhatHappens = "During the update Power Outputs 2 and 3, the Dew Channels, the motors and the light go off. The Host Output stays on. " +
        "The settings that are saved in the box stay. To keep a copy of them, choose \"" + ProfileTexts.SaveNew + "\" on the page " + ProfileTexts.Page + " first.";

    public const string Unsaved = "The box has settings that are not saved. They will be lost. To keep them, choose \"" + Texts.SaveToBox + "\" on the page " + Texts.SettingsPage + " first.";

    public const string Starting = "Starting the bootloader of the box.";
    public const string Looking = "Waiting for the bootloader.";
    public const string Writing = "Writing the firmware. Do not unplug the box and do not switch it off.";
    public const string Waiting = "The firmware is written. Waiting for the box.";
    public const string Checking = "Checking the box.";

    public const string Moves = "Something moves, so the update did not start and nothing was changed. Choose \"" + Texts.StopAll + "\" or wait, then try again.";
    public const string Left = "The firmware was written, but not checked, because the app was disconnected from the box. The page " + StatusTexts.Page + " tells whether the box is in safe mode.";

    public const string NoDfuUtil = "The program dfu-util, which writes the firmware, does not work. Install the app again.";
    public const string NoTemporaryFile = "The firmware could not be copied to the folder for temporary files. Check that the disk is not full.";
    public const string CannotClose = "The firmware is being written. Closing the app now could leave the box without working firmware.";

    // These stay on the page when another box is connected, so they name theirs. They say only what the app has seen.

    /// <summary>After what is wrong with this computer.</summary>
    public static string AfterThat(string serial) => "Leave the box with serial number " + serial + " connected and switched on, and choose \"" + TryAgain + "\" after that.";

    public static string NoBootloader(string serial) => "This computer did not find the bootloader of the box with serial number " + serial + ". Nothing was written. Choose \"" + TryAgain +
        "\" to look again, or disconnect 12 V and USB from the box and connect them again: it then starts with its old firmware.";

    /// <summary>After a write has begun, so the old firmware can be gone.</summary>
    public static string NoBootloaderAgain(string serial) => "This computer did not find the bootloader of the box with serial number " + serial +
        ". Its firmware may not be complete. Check its USB cable, leave it switched on, and choose \"" + TryAgain + "\".";

    public static string NotWritten(string serial) => "The update of the box with serial number " + serial +
        " failed. The firmware was not written completely. Leave the box connected and switched on, and choose \"" + TryAgain + "\".";

    public static string NotBack(string serial) => "The firmware was written, but the box with serial number " + serial +
        " has not come back. Disconnect 12 V and USB from the box, then connect them again. This page tells the result as soon as the app is connected to the box. If it does not come back, choose \"" +
        TryAgain + "\" to write the firmware once more.";

    /// <summary>The box answers although the update has not ended well.</summary>
    public static string Runs(string serial, string firmware) => "The update was not completed. The box with serial number " + serial + " runs " + firmware + ". Choose \"" + Update + "\" to start again.";

    public static string Updating(string serial, string firmware) => Texts.Serial(serial) + "." + (firmware == "" ? "" : " Before the update: " + firmware + ".");

    public static string Question(string box, string serial, string firmware, string file) =>
        "Write " + file + " to " + box + " (serial number " + serial + ", now " + firmware + ")?";

    /// <param name="before">Empty if the box was in its bootloader already.</param>
    public static string Versions(string before, string after) => before == "" ? "The box runs " + after + "." : before == after
        ? "The box runs " + after + ", the same version as before."
        : "The box now runs " + after + ". Before it was " + before + ".";

    public static string Done(string before, string after) => "The update is done. " + Versions(before, after);

    public static string SafeMode(string before, string after) => "The update failed: the box is in safe mode. " + Versions(before, after) +
        " The firmware stopped responding and the watchdog restarted the box. Update with another firmware file. The page " + StatusTexts.Page + " explains safe mode.";

    public static string NotChecked(string before, string after) => "The firmware was written, but the box did not tell whether it is in safe mode. " + Versions(before, after) +
        " Look at the page " + StatusTexts.Page + ".";

    public static string LastStart(ResetInfo info) => "Last start: " +
        (info.Causes == ResetCauses.None ? StatusTexts.NotKnown : string.Join(", ", BoxText.Describe(info.Causes))) + ". Safe mode: " + (info.SafeMode ? StatusTexts.Yes : StatusTexts.No) + ".";
}
