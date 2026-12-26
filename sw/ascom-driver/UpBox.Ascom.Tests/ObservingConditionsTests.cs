// SPDX-License-Identifier: GPL-3.0-or-later

using System.Runtime.CompilerServices;
using ASCOM;
using ASCOM.DeviceInterface;
using UpBox.Protocol;
using UpBox.Protocol.Tests;

namespace UpBox.Ascom.Tests;

/// <summary>The weather device without COM and without a registration, against a fake box and the simulator (#294).</summary>
public sealed class ObservingConditionsTests : IDisposable
{
    private const string Air = "W,2,83,931,72", NoSensor = "ERR,14";

    private static readonly UsbPort Port = new("COM5", 0x1209, 0x0001, FakeBox.Serial);

    private static readonly string[] Measured = ["Temperature", "Humidity", "DewPoint"];

    private static readonly string[] NotMeasured =
        ["CloudCover", "Pressure", "RainRate", "SkyBrightness", "SkyQuality", "SkyTemperature", "StarFWHM", "WindDirection", "WindGust", "WindSpeed"];

    private readonly FakeBox fake = new();
    private readonly List<DeviceBase> devices = [];
    private readonly SharedBox shared;
    private long now; // of the clock for the age of the values
    private int pollMs = 50;
    private volatile FakeLink? link;

    public ObservingConditionsTests()
    {
        AnswerAsABox(fake);
        shared = NewShared(fake, () => pollMs, () => Volatile.Read(ref now), opened => link = opened);
    }

    public void Dispose()
    {
        foreach (DeviceBase device in devices) device.Dispose();
    }

    private static void AnswerAsABox(FakeBox fake)
    {
        fake.Answers[":90#"] = Air;
        fake.Answers[":40#"] = "H,350,3300,,,0,0,215,400,,,"; // the inside air, which is never the weather
        fake.Answers[":60#"] = "P,3,1,,0,,0,";
        fake.Answers[":61,2,1#"] = "OK";
        for (int n = 1; n <= 4; n++)
        {
            fake.Answers[$":51,po.{n}.name#"] = "";
            fake.Answers[$":51,po.{n}.protect#"] = "0";
        }
    }

    private static SharedBox NewShared(FakeBox fake, Func<int> pollMs, Func<long>? clock, Action<FakeLink> opened) => new(_ =>
    {
        var session = new BoxSession(null, null, () => [Port], port =>
        {
            ILink link = fake.Open(port);
            opened((FakeLink)link);
            return link;
        }, new(CommandMs: 300, RetryMs: 50, PollMs: pollMs()));
        session.Add(Polls.Status);
        session.Add(Polls.Housekeeping);
        session.Add(Polls.PowerOutputs);
        return session;
    }, new FakeChosenBox(), clock: clock);

    private IObservingConditionsV2 Device(SharedBox? box = null)
    {
        var device = new ObservingConditions(box ?? shared);
        devices.Add(device);
        return device;
    }

    private IObservingConditionsV2 Connected()
    {
        IObservingConditionsV2 device = Device();
        device.Connected = true;
        return device;
    }

    private ISwitchV3 ConnectedSwitch()
    {
        var device = new Switch(shared);
        devices.Add(device);
        device.Connected = true;
        return device;
    }

    private static void Eventually(Func<bool> condition) => Assert.True(SpinWait.SpinUntil(condition, 10000));

    private static object Get(IObservingConditionsV2 device, string property)
    {
        try { return typeof(IObservingConditionsV2).GetProperty(property)!.GetValue(device); }
        catch (System.Reflection.TargetInvocationException e) { throw e.InnerException!; }
    }

    private static bool HasNoValue(IObservingConditionsV2 device, string property) =>
        Record.Exception(() => Get(device, property)) is ValueNotSetException;

    private static Dictionary<string, object> State(IObservingConditionsV2 device) =>
        ((System.Collections.IEnumerable)device.DeviceState).Cast<IStateValue>().ToDictionary(v => v.Name, v => v.Value);

    private int Asked => fake.Sent.Count(c => c == ":90#");

    // ---------------------------------------------------------------- the values

    [Theory]
    [InlineData(Air, 8.3, 93.1, 7.2)]
    [InlineData("W,2,-152,1000,-152", -15.2, 100, -15.2)]
    [InlineData("W,2,0,0,-400,7", 0, 0, -40)] // with a field of newer firmware
    public void It_shows_what_the_box_measures(string answer, double temperature, double humidity, double dewPoint)
    {
        fake.Answers[":90#"] = answer;
        IObservingConditionsV2 device = Connected();
        Assert.Equal((temperature, humidity, dewPoint), (device.Temperature, device.Humidity, device.DewPoint));
    }

    [Fact]
    public void Without_a_sensor_it_connects_and_has_no_values()
    {
        fake.Answers[":90#"] = NoSensor;
        IObservingConditionsV2 device = Connected();

        Assert.True(device.Connected);
        Assert.All(Measured, name => Assert.True(HasNoValue(device, name)));
        Assert.Contains("plugged in", Assert.Throws<ValueNotSetException>(() => device.Temperature).Message);
    }

    [Fact]
    public void Unplugging_the_sensor_removes_the_values_and_plugging_it_in_brings_them_back()
    {
        IObservingConditionsV2 device = Connected();
        Assert.Equal(8.3, device.Temperature);

        fake.Answers[":90#"] = NoSensor;
        Eventually(() => HasNoValue(device, "Temperature"));
        Assert.All(Measured, name => Assert.True(HasNoValue(device, name)));
        Assert.Empty(State(device)); // without a time too
        Assert.True(device.Connected);

        fake.Answers[":90#"] = "W,2,84,931,73";
        Eventually(() => !HasNoValue(device, "Temperature"));
        Assert.Equal((8.4, 93.1, 7.3), (device.Temperature, device.Humidity, device.DewPoint));
        Assert.Equal(1, fake.Openings);
    }

    [Fact]
    public void An_answer_that_is_not_understood_leaves_no_old_value()
    {
        IObservingConditionsV2 device = Connected();
        fake.Answers[":90#"] = "W,garbage";
        Eventually(() => HasNoValue(device, "Temperature"));
        Assert.True(device.Connected);
    }

    [Fact]
    public void A_field_without_a_value_does_not_take_the_others_away()
    {
        fake.Answers[":90#"] = "W,2,83,,";
        IObservingConditionsV2 device = Connected();
        Assert.Equal(8.3, device.Temperature);
        Assert.True(HasNoValue(device, "Humidity"));
        Assert.True(HasNoValue(device, "DewPoint"));
        Assert.Equal(["Temperature", "TimeStamp"], State(device).Keys.OrderBy(k => k));
        Assert.Equal(-1, device.TimeSinceLastUpdate("Humidity"));
        Assert.True(device.TimeSinceLastUpdate("Temperature") >= 0);
    }

    [Fact]
    public void Firmware_that_does_not_know_the_sensor_cannot_be_connected()
    {
        fake.Answers[":90#"] = "ERR,10";
        IObservingConditionsV2 device = Device();
        Assert.Contains("firmware", Assert.Throws<DriverException>(() => device.Connected = true).Message);
        Assert.False(device.Connected);
    }

    [Fact]
    public void The_state_has_the_three_values_and_the_time()
    {
        Dictionary<string, object> state = State(Connected());
        Assert.Equal(4, state.Count);
        Assert.Equal((8.3, 93.1, 7.2), ((double)state["Temperature"], (double)state["Humidity"], (double)state["DewPoint"]));
        Assert.InRange((DateTime)state["TimeStamp"], DateTime.Now.AddMinutes(-1), DateTime.Now.AddSeconds(1));
    }

    /// <summary>The PC of a test can have UTC, where a wrong time looks right. So this one runs with the time of India, 5.5 h ahead.</summary>
    [Fact]
    public void Both_devices_give_the_local_time()
    {
        AppDomain domain = AppDomain.CreateDomain("driver in India", null, AppDomain.CurrentDomain.SetupInformation);
        try
        {
            DriverProcess driver = NewProcess(domain);
            driver.SetLocalZone("India Standard Time");
            driver.Start();
            DateTime there = DateTime.UtcNow.AddHours(5.5);
            Assert.All(driver.TimeStamps, ticks => Assert.InRange(new DateTime(ticks), there.AddMinutes(-1), there.AddMinutes(1)));
        }
        finally { AppDomain.Unload(domain); }
    }

    // ---------------------------------------------------------------- the other members

    [Fact]
    public void Everything_else_is_not_implemented()
    {
        IObservingConditionsV2 device = Connected();
        Assert.All(NotMeasured, name => Assert.Throws<PropertyNotImplementedException>(() => Get(device, name)));
        Assert.All(NotMeasured, name => Assert.Throws<MethodNotImplementedException>(() => device.SensorDescription(name)));
        Assert.All(NotMeasured, name => Assert.Throws<MethodNotImplementedException>(() => device.TimeSinceLastUpdate(name)));
    }

    [Fact]
    public void The_average_period_is_always_0()
    {
        IObservingConditionsV2 device = Connected();
        device.AveragePeriod = 0;
        foreach (double other in new[] { -2, 0.001, 5, double.NaN, double.PositiveInfinity })
            Assert.Throws<InvalidValueException>(() => device.AveragePeriod = other);
        Assert.Equal(0, device.AveragePeriod);
    }

    [Fact]
    public void The_sensors_are_described_in_any_case_and_without_a_connection()
    {
        IObservingConditionsV2 device = Device();
        Assert.Contains("temperature", device.SensorDescription("TEMPERATURE"));
        Assert.Contains("humidity", device.SensorDescription("humidity"));
        Assert.Contains("dew point", device.SensorDescription("DewPoint").ToLowerInvariant());
        Assert.Throws<MethodNotImplementedException>(() => device.SensorDescription("windspeed"));
        foreach (string? wrong in new[] { "", null, "AveragePeriod", "Rain" })
            Assert.Throws<InvalidValueException>(() => device.SensorDescription(wrong!));
        Assert.Equal(0, fake.Openings);
    }

    [Fact]
    public void Not_connected_it_says_what_it_is_and_nothing_else()
    {
        IObservingConditionsV2 device = Device();
        Assert.Equal("UpBox Ambient Sensor", device.Name);
        Assert.InRange(device.Description.Length, 1, 64); // the limit of ASCOM, for image headers
        Assert.All(Measured.Append("AveragePeriod").Append("DeviceState"), name => Assert.Throws<NotConnectedException>(() => Get(device, name)));
        Assert.Throws<NotConnectedException>(() => device.AveragePeriod = 0);
        Assert.Throws<NotConnectedException>(() => device.TimeSinceLastUpdate("Temperature"));
        Assert.Throws<NotConnectedException>(() => device.Refresh());
        Assert.Equal(0, fake.Openings);
    }

    // ---------------------------------------------------------------- the age of a value

    [Fact]
    public void The_age_of_a_value_starts_again_with_each_answer_that_has_one()
    {
        IObservingConditionsV2 device = Connected();
        fake.Answers[":90#"] = NoSensor;
        Eventually(() => HasNoValue(device, "Temperature"));
        double before = device.TimeSinceLastUpdate("Temperature");

        Interlocked.Add(ref now, 7500);
        Assert.Equal(before + 7.5, device.TimeSinceLastUpdate("dewpoint"), 3);
        Assert.Equal(before + 7.5, device.TimeSinceLastUpdate(""), 3); // the newest of all

        fake.Answers[":90#"] = Air;
        Eventually(() => !HasNoValue(device, "Temperature"));
        Assert.All(Measured, name => Assert.Equal(0, device.TimeSinceLastUpdate(name)));
    }

    [Fact]
    public void A_value_that_never_came_has_a_negative_age()
    {
        fake.Answers[":90#"] = NoSensor;
        IObservingConditionsV2 device = Connected();
        Assert.All(Measured.Append(""), name => Assert.Equal(-1, device.TimeSinceLastUpdate(name)));
        foreach (string wrong in new[] { "AveragePeriod", "Rain", " " })
            Assert.Throws<InvalidValueException>(() => device.TimeSinceLastUpdate(wrong));
    }

    [Fact]
    public void The_age_goes_on_through_a_loss_of_the_box()
    {
        IObservingConditionsV2 device = Connected();
        fake.Answers[":90#"] = NoSensor;
        fake.Unplug();
        Interlocked.Add(ref now, 60000);
        Eventually(() => device.Connected && HasNoValue(device, "Temperature"));
        Assert.Equal(60, device.TimeSinceLastUpdate("Temperature"));
    }

    [Fact]
    public void After_the_port_was_closed_the_age_starts_anew()
    {
        IObservingConditionsV2 device = Connected();
        Assert.True(device.TimeSinceLastUpdate("") >= 0);
        device.Disconnect(); // the last one

        fake.Answers[":90#"] = NoSensor;
        device.Connected = true;
        Assert.Equal(2, fake.Openings);
        Assert.All(Measured.Append(""), name => Assert.Equal(-1, device.TimeSinceLastUpdate(name)));
    }

    // ---------------------------------------------------------------- Refresh

    /// <summary>With a poll only every 10 minutes, so that what is read can only come from Refresh.</summary>
    [Fact]
    public void Refresh_asks_the_box_once_and_the_value_is_there_when_it_returns()
    {
        pollMs = 600000;
        IObservingConditionsV2 device = Connected();
        int before = Asked;

        fake.Answers[":90#"] = "W,2,99,500,1";
        Assert.Equal(8.3, device.Temperature);
        device.Refresh();
        Assert.Equal((9.9, 50, 0.1), (device.Temperature, device.Humidity, device.DewPoint));
        Assert.Equal(before + 1, Asked);

        fake.Answers[":90#"] = NoSensor;
        device.Refresh(); // that there is no sensor is an answer too
        Assert.True(HasNoValue(device, "Temperature"));
    }

    [Theory]
    [InlineData(null)]
    [InlineData("W,garbage")]
    public void A_refresh_without_an_answer_is_an_error(string? answer)
    {
        pollMs = 600000;
        IObservingConditionsV2 device = Connected();
        fake.Answers[":90#"] = answer;
        Assert.Contains(":90#", Assert.Throws<DriverException>(() => device.Refresh()).Message);
    }

    [Fact]
    public void A_refresh_that_a_loss_interrupts_says_so()
    {
        pollMs = 600000;
        IObservingConditionsV2 device = Connected();
        fake.OnCommand = c =>
        {
            if (c == ":90#") fake.Unplug();
        };
        Assert.Throws<NotConnectedException>(() => device.Refresh());
    }

    // ---------------------------------------------------------------- together with the Switch device

    [Fact]
    public void Both_devices_use_one_connection_and_the_sensor_is_asked_once()
    {
        pollMs = 600000;
        ISwitchV3 outputs = ConnectedSwitch();
        IObservingConditionsV2 weather = Connected();

        Assert.Equal((8.3, 93.1, 7.2), (weather.Temperature, weather.Humidity, weather.DewPoint));
        Assert.Equal((8.3, 93.1, 7.2), (outputs.GetSwitchValue(20), outputs.GetSwitchValue(21), outputs.GetSwitchValue(22)));
        Assert.Equal((1, 1), (fake.Openings, Asked));

        fake.Answers[":90#"] = NoSensor;
        weather.Refresh();
        Assert.True(HasNoValue(weather, "Temperature"));
        Assert.Equal(-100, outputs.GetSwitchValue(20)); // a switch cannot have no value
    }

    [Fact]
    public void Each_works_on_while_the_other_disconnects_and_the_last_one_frees_the_port()
    {
        ISwitchV3 outputs = ConnectedSwitch();
        IObservingConditionsV2 weather = Connected();

        outputs.Disconnect();
        Assert.True(weather.Connected);
        fake.Answers[":90#"] = "W,2,90,931,72";
        Eventually(() => weather.Temperature == 9);
        Assert.Throws<NotConnectedException>(() => outputs.GetSwitch(1));

        outputs.Connected = true;
        weather.Disconnect();
        Assert.False(weather.Connected);
        Assert.Throws<NotConnectedException>(() => weather.Temperature);
        outputs.SetSwitch(1, true);
        Assert.True(link!.IsOpen);

        outputs.Disconnect();
        Assert.False(link.IsOpen);
        Assert.Equal(1, fake.Openings);
    }

    [Fact]
    public void A_loss_is_reported_to_both_and_both_are_restored()
    {
        ISwitchV3 outputs = ConnectedSwitch();
        IObservingConditionsV2 weather = Connected();

        fake.OpenError = new LinkException(LinkFault.NotFound, "COM5 does not exist.");
        fake.Unplug();
        Eventually(() => !outputs.Connected && !weather.Connected);
        Assert.All(Measured, name => Assert.Throws<NotConnectedException>(() => Get(weather, name)));

        fake.Answers[":90#"] = "W,2,90,931,72";
        fake.OpenError = null;
        Eventually(() => outputs.Connected && weather.Connected);
        Assert.Equal(9, weather.Temperature); // never the one from before
    }

    /// <summary>
    /// The driver process counts the objects in the hands of programs, and other tests use that count too. So this one
    /// has an AppDomain of its own, which has a count of its own, as a new process has.
    /// </summary>
    [Fact]
    public void The_process_ends_after_the_last_of_both_devices_is_gone()
    {
        AppDomain domain = AppDomain.CreateDomain("driver", null, AppDomain.CurrentDomain.SetupInformation);
        try
        {
            DriverProcess driver = NewProcess(domain);
            driver.Start();
            driver.DisposeSwitch();
            Assert.False(driver.EndsWithin(4000)); // more than the 1 s without devices that end it here, and its look once a second
            Assert.Equal(8.3, driver.Temperature);

            driver.ForgetWeather();
            Assert.True(driver.EndsWithin(30000));
            Assert.False(driver.IsPortOpen);
        }
        finally { AppDomain.Unload(domain); }
    }

    private static DriverProcess NewProcess(AppDomain domain) =>
        (DriverProcess)domain.CreateInstanceAndUnwrap(typeof(DriverProcess).Assembly.FullName, typeof(DriverProcess).FullName);

    public sealed class DriverProcess : MarshalByRefObject
    {
        private readonly Thread waiting = new(() => Server.WaitUntilIdle(1000)) { IsBackground = true };
        private FakeLink? link;
        private Switch? outputs;
        private ObservingConditions? weather;

        public double Temperature => weather!.Temperature;

        public bool IsPortOpen => link!.IsOpen;

        /// <summary>Of the Switch and of the weather device. As ticks, because a DateTime can change on its way to another AppDomain.</summary>
        public long[] TimeStamps => [.. new DeviceBase[] { outputs!, weather! }.Select(device =>
            ((DateTime)((System.Collections.IEnumerable)device.DeviceState).Cast<IStateValue>().Single(v => v.Name == "TimeStamp").Value).Ticks)];

        /// <summary>.NET Framework has no way to do this but its own cache, which each AppDomain has for itself.</summary>
        public void SetLocalZone(string id)
        {
            const System.Reflection.BindingFlags hidden = System.Reflection.BindingFlags.NonPublic | System.Reflection.BindingFlags.Static | System.Reflection.BindingFlags.Instance;
            _ = TimeZoneInfo.Local; // fills the cache
            object cache = typeof(TimeZoneInfo).GetField("s_cachedData", hidden)!.GetValue(null);
            cache.GetType().GetField("m_localTimeZone", hidden)!.SetValue(cache, TimeZoneInfo.FindSystemTimeZoneById(id));
            Assert.Equal(id, TimeZoneInfo.Local.Id);
        }

        [MethodImpl(MethodImplOptions.NoInlining)]
        public void Start()
        {
            var fake = new FakeBox();
            AnswerAsABox(fake);
            SharedBox box = NewShared(fake, () => 50, null, opened => link = opened);
            outputs = new Switch(box) { Connected = true };
            weather = new ObservingConditions(box) { Connected = true };
            waiting.Start();
        }

        public void DisposeSwitch()
        {
            outputs!.Dispose();
            outputs = null;
        }

        /// <summary>As after a program that ended without disconnecting: COM lets go of its object, and nobody disposes it.</summary>
        public void ForgetWeather() => weather = null;

        public bool EndsWithin(int milliseconds) => waiting.Join(milliseconds);
    }

    // ---------------------------------------------------------------- the simulator

    [SimulatorFact]
    public void In_the_simulator_the_sensor_comes_goes_and_comes_back()
    {
        using var simulator = new Simulator("--port 0 --speed 10"); // a change shows after 5 s of the box, unplugging after 15 s
        IObservingConditionsV2 device = Device(new SharedBox(_ => BoxSession.ForSimulator(simulator.Address), new FakeChosenBox()));
        device.Connected = true;
        Assert.All(Measured, name => Assert.True(HasNoValue(device, name)));

        simulator.Tell("inside 21.5 40\nambient 8 93");
        Eventually(() => !HasNoValue(device, "Temperature"));
        Assert.Equal((8, 93), (device.Temperature, device.Humidity));
        Assert.InRange(device.DewPoint, 6.8, 7.0); // 6.9 °C by the Magnus formula over water
        string[] answer = ((DeviceBase)device).CommandString(":90#", true).Split(',');
        Assert.Equal(answer[4], (device.DewPoint * 10).ToString("0"));

        simulator.Tell("ambient none");
        Eventually(() => Measured.All(name => HasNoValue(device, name)));
        Assert.True(device.Connected);
        Assert.True(device.TimeSinceLastUpdate("") >= 0);

        simulator.Tell("ambient -5 80");
        Eventually(() => !HasNoValue(device, "Temperature"));
        Assert.Equal((-5, 80), (device.Temperature, device.Humidity));
    }
}
