// SPDX-License-Identifier: GPL-3.0-or-later

using System.Globalization;
using UpBox.Protocol;

namespace UpBox.ControlApp;

/// <summary>The texts of the page with the Dew Channels, the sensors and the fan. A part of <see cref="Texts"/> in a file of its own.</summary>
public static class DewTexts
{
    public const string Page = "Dew and sensors";
    public const string NeedsABox = "The values come from the box. Connect to it on the page Boxes.";
    public const string Waiting = "Waiting for the answer of the box.";
    public const string Missing = "missing";

    // Dew Channels
    public const string DewIntroduction = "A change works at once. What a channel does at power-up is on the page Settings.";
    public const string Off = "Off";
    public const string Manual = "Manual";
    public const string Automatic = "Automatic";
    public const string Chosen = "selected"; // for a screen reader
    public const string Level = "Heating level";
    public const string Current = "Current while on"; // the heater is switched on and off all the time, and the box measures only while it is on
    public const string Probe = "Dew Probe";
    public const string ManualLevel = "Set level";
    public const string NotKnown = "–";
    public const string NotMeasured = "not measured";
    public const string ClearFault = "Clear fault";
    public const string NoPower = "No 12 V. The channel stays off without it.";
    public const string WaitsForPower = "No 12 V. The channel heats again when it is back.";
    public const string LastLevel = "The box applies 0 % now. The slider shows the last manual level that is known.";
    public const string LevelNotKnown = "The box applies 0 % now. The slider starts at 0 until the manual level of the box is known.";
    public const string ReducedNow = "The box heats less now, to protect the input.";
    public const string LevelDropped = "The level was not set, because the box may have restarted. Choose it again.";
    public const string NoProbe = "The Dew Probe gives no reading, so the box sets the level from air temperature and dew point.";
    public const string SafeModeAutomatic = "In safe mode the box does not follow the dew point. It heats with at most 30 %.";
    public const string SafeModeManual = "In safe mode the box limits the heating, so it may heat less than the set level.";

    // sensors
    public const string AirSection = "Air outside (Ambient Sensor)";
    public const string AirTemperature = "Temperature";
    public const string AirHumidity = "Humidity";
    public const string DewPoint = "Dew point";
    public const string BoxSection = "Inside the box";
    public const string InsideTooWarm = "Warmer than the limit in the Box Settings.";
    public const string NotInSafeMode = "not measured in safe mode";

    // fan
    public const string FanSection = "Fan";
    public const string FanStateRow = "State";
    public const string FanLevel = "Level";
    public const string FanSpeed = "Speed";
    public const string FanFollows = "The box sets the level by its processor temperature.";
    public const string FanNotFitted = "not connected";
    public const string FanNotFittedHint = "If there is one, set \"Fan connected\" on the page Box Settings.";
    public const string FanInSafeMode = "off in safe mode";
    public const string FanStalled = "The fan does not turn, or its supply has a fault. The box tries again by itself. Check that the fan can turn, and its cable.";
    public const string FanFailed = "The box has given up after three new starts. Check that the fan can turn, and its cable, then clear the fault. " +
        "A fan without a speed signal looks the same.";

    public static string Percent(int value) => value.ToString(CultureInfo.InvariantCulture) + " %";

    public static string Celsius(double? value) => value is { } v ? v.ToString("0.0", CultureInfo.InvariantCulture) + " °C" : Missing;

    public static string Humidity(double? value) => value is { } v ? v.ToString("0.0", CultureInfo.InvariantCulture) + " %" : Missing;

    public static string Amperes(int? milliamperes) => milliamperes is { } ma ? (ma / 1000.0).ToString("0.00", CultureInfo.InvariantCulture) + " A" : NotMeasured;

    public static string Rpm(int? value) => value is { } v ? v.ToString(CultureInfo.InvariantCulture) + " rpm" : NotMeasured;

    public static string Unknown(int number) => "unknown (" + number.ToString(CultureInfo.InvariantCulture) + ")";

    public static string Target(double dewPoint, double offset) =>
        "Target " + Celsius(dewPoint + offset) + ", " + Celsius(offset) + " above the dew point.";

    /// <param name="level">Null while the setting is not read.</param>
    public static string NoAmbientSensor(int? level) => "The Ambient Sensor is missing. The box heats with " + (level is { } l ? Percent(l) : "the level from the settings") +
        ", at the latest 60 s after the last reading.";

    public static string HighestLevel(int max) => "The highest level in the settings is " + Percent(max) + ".";

    /// <param name="isSetLevelShown">False if the set level is above the highest one, where the slider ends.</param>
    public static string Reduced(int applied, bool isSetLevelShown) =>
        "Reduced to " + Percent(applied) + " to protect the input." + (isSetLevelShown ? " The slider shows the set level." : "");

    /// <param name="why">From <see cref="BoxText.DescribeFault"/>.</param>
    public static string Fault(string why) => char.ToUpperInvariant(why[0]) + why[1..] + ". Remove the cause, then clear the fault. The channel stays off after that.";

    public static string OfFan(FanState state) => state switch
    {
        FanState.NotFitted => FanNotFitted,
        FanState.Idle => "off",
        FanState.Running => "running",
        FanState.Stalled => "standing still",
        FanState.Failed => "failed",
        _ => Unknown((int)state),
    };
}
