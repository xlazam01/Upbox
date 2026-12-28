// SPDX-License-Identifier: GPL-3.0-or-later

namespace UpBox.ControlApp;

/// <summary>The texts for a box that waits in its bootloader, and for a bootloader that cannot be used.</summary>
public static class RecoveryTexts
{
    public const string Notice = "A device waits in its USB bootloader. It can be an UpBox whose update was interrupted. The page " + UpdateTexts.Page + " can finish the update.";
    public const string Finish = "Finish update";

    public const string WhatHappens = "The app cannot see what this device is: every STM32 microcontroller with USB has the same bootloader. " +
        "If it is something other than an UpBox, its firmware will be lost. Only the mark in the file says which model the firmware is for.";

    public const string UdevRule = """
        SUBSYSTEM=="usb", ATTR{idVendor}=="0483", ATTR{idProduct}=="df11", MODE="0660", GROUP="plugdev", TAG+="uaccess"
        """;

    /// <summary>The name is the one that the bootloader of the prototype gives itself, and Zadig lists devices by that.</summary>
    public const string NoDriver = "Windows has no WinUSB driver for the bootloader. It is needed once on each computer, and installing it needs administrator rights. " +
        "Download Zadig from https://zadig.akeo.ie and start it. Choose \"DFU in FS Mode\" with the USB ID 0483 DF11 in its list. If it is not there, select \"List All Devices\" in the menu Options. " +
        "Choose no other device: Zadig replaces the driver of the device you choose, and that device can stop working. Select WinUSB as the driver and install it.";

    public const string NoPermission = "Your user may not use the bootloader, because its udev rule is missing. Create the file /etc/udev/rules.d/60-upbox.rules as root with this line:\n" +
        UdevRule + "\nThen run: sudo udevadm control --reload && sudo udevadm trigger";

    public const string InUse = "Another program uses the bootloader, for example STM32CubeProgrammer or another window of this app. Close it, or wait until it has finished.";

    public const string OtherWindow = "Another window of this app is updating a box. Wait until it has finished.";

    /// <summary>After the box was not found, so it cannot be the one with these problems.</summary>
    public static string AnotherDevice(IReadOnlyList<string> problems) => "Another device that waits in its bootloader cannot be used. What follows is about that device, not about the box: " + string.Join(" ", problems);

    /// <summary>The device is one of several that cannot be used, for different reasons.</summary>
    public static string OneOf(IReadOnlyList<string> problems) => problems.Count == 1 ? problems[0]
        : "Several bootloaders cannot be used, for different reasons. The app cannot tell which reason is that of the box: " + string.Join(" ", problems);

    /// <summary>After what is wrong, before anything was written.</summary>
    public const string NothingWritten = "Nothing was written. This page offers to finish the update as long as the bootloader is connected.";

    public static string Other(string code) => "The bootloader could not be opened (" + code + "). Disconnect the USB cable of the box and connect it again.";

    /// <param name="name">Null if this computer does not know the serial number. Empty if the box has no name.</param>
    public static string Offer(string serial, string? name) => "The device with serial number " + serial + " waits in its bootloader. " + (name switch
    {
        null => "It can be an UpBox whose update was interrupted, but also another device.",
        "" => "An UpBox with this serial number was connected to this computer before.",
        _ => "The box \"" + name + "\" with this serial number was connected to this computer before.",
    });

    public static string Question(string file, string serial) => "Write " + file + " to the device with serial number " + serial + "?";

    public static string IsMine(string model) => "This device is my UpBox, and its model is " + model + ".";

    public static string NotFound(string serial) => "The bootloader with serial number " + serial +
        " is not there any more. Nothing was written. Check the USB cable and that the box is switched on. This page offers to finish the update as soon as the bootloader is back.";

    public static string NotWritten(string serial) => "The firmware was not written completely to the device with serial number " + serial +
        ". Check the USB cable and leave the box switched on. This page offers to finish the update as soon as the bootloader is there.";

    public static string NotBack(string serial) => "The firmware was written, but the box with serial number " + serial +
        " has not started. After an interrupted update this is normal: disconnect 12 V and USB from the box, then connect them again. This page tells the result as soon as the app is connected to the box. " +
        "If the box still does not start, the file may be for another model, or the device is not an UpBox.";
}
