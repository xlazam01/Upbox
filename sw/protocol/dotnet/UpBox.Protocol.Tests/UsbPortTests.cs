// SPDX-License-Identifier: MIT

using Xunit.Abstractions;

namespace UpBox.Protocol.Tests;

public class UsbPortTests(ITestOutputHelper output)
{
    private static readonly UsbPort Box = new("COM5", 0x1209, 0x0001, "51AB00000010");

    [Fact]
    public void Lists_the_ports_of_this_computer()
    {
        // What is plugged in differs from PC to PC, so this proves only that the system answers a normal user.
        foreach (UsbPort port in UsbPort.List()) output.WriteLine(port + (port.MayBeUpBox ? "  <- may be an UpBox" : ""));
    }

    [Theory]
    [InlineData(@"USB\VID_1209&PID_0001\51AB00000010", 0x1209, 0x0001, "51AB00000010")]
    [InlineData(@"USB\VID_1A86&PID_7523\5&2C5D0B7&0&3", 0x1A86, 0x7523, null)]
    [InlineData(@"USB\VID_0483&PID_374B&MI_02\7&1F3A9E1&0&0002", 0x0483, 0x374B, null)]
    public void A_windows_device_id_holds_vid_pid_and_serial(string id, int vendor, int product, string? serial)
    {
        Assert.True(WindowsUsb.TryParse(id, out int v, out int p, out string? s));
        Assert.Equal((vendor, product, serial), (v, p, s));
    }

    [Theory]
    [InlineData(@"USB\ROOT_HUB30\4&1B2C3D4&0&0")]
    [InlineData(@"USB\VID_XYZ&PID_0001\1")]
    public void Other_windows_devices_are_left_out(string id)
    {
        Assert.False(WindowsUsb.TryParse(id, out _, out _, out _));
    }

    [Fact]
    public void Linux_ports_come_from_sysfs()
    {
        string root = Path.Combine(Path.GetTempPath(), "upbox-" + Guid.NewGuid().ToString("N"));
        try
        {
            // the kernel names interfaces 1-2:1.0; Windows, where this test also runs, forbids the colon
            Device("1-2", "1209", "0001", "51AB00000010", "1-2_1.0/tty/ttyACM0", "1-2_1.1");
            Device("1-3", "1a86", "7523", null, "1-3_1.0/ttyUSB0/tty/ttyUSB0");
            Device("usb1", "1d6b", "0002", "0000:00:14.0", "1-2"); // a hub holds its devices, not their ports

            UsbPort[] expected =
            [
                new("/dev/ttyACM0", 0x1209, 0x0001, "51AB00000010"),
                new("/dev/ttyUSB0", 0x1A86, 0x7523, null),
            ];
            Assert.Equal(expected, LinuxUsb.List(root).OrderBy(p => p.Name));
        }
        finally
        {
            Directory.Delete(root, true);
        }

        void Device(string name, string vendor, string product, string? serial, params string[] directories)
        {
            string device = Path.Combine(root, name);
            foreach (string d in directories) Directory.CreateDirectory(Path.Combine(device, d));
            File.WriteAllText(Path.Combine(device, "idVendor"), vendor + "\n");
            File.WriteAllText(Path.Combine(device, "idProduct"), product + "\n");
            if (serial != null) File.WriteAllText(Path.Combine(device, "serial"), serial + "\n");
        }
    }

    [Fact]
    public void Only_the_vid_and_pid_of_upbox_match()
    {
        Assert.True(Box.MayBeUpBox);
        Assert.False((Box with { ProductId = 0x0002 }).MayBeUpBox);
        Assert.False((Box with { VendorId = 0x0483 }).MayBeUpBox);
    }

    /// <summary>
    /// The first look that sees a change reports it. How often the watcher looks is not checked: on a busy PC the looks
    /// come later, whatever the pause is.
    /// </summary>
    [Fact]
    public void Plugging_and_unplugging_is_reported_by_the_look_that_sees_it()
    {
        UsbPort other = new("COM7", 0x1A86, 0x7523, null);
        UsbPort[] plugged = [other];
        bool broken = false;
        int looks = 0, changedAt = 0; // only the watcher's thread uses them
        UsbPort[] last = plugged;
        var events = new System.Collections.Concurrent.BlockingCollection<(string Event, int LooksLate)>();
        using var watcher = new BoxWatcher(
            () =>
            {
                looks++;
                if (Volatile.Read(ref broken)) throw new IOException();
                UsbPort[] now = Volatile.Read(ref plugged);
                if (now != last) (last, changedAt) = (now, looks);
                return now;
            }, TimeSpan.FromMilliseconds(500));
        watcher.Appeared += p => events.Add(("+" + p.Name, looks - changedAt));
        watcher.Disappeared += p => events.Add(("-" + p.Name, looks - changedAt));
        watcher.Start();

        Volatile.Write(ref plugged, [other, Box]);
        Assert.Equal("+COM5", Next());
        Assert.Equal([Box], watcher.Current);

        // back on another port: gone, and there again
        Volatile.Write(ref plugged, [other, Box with { Name = "COM6" }]);
        Assert.Equal("-COM5", Next());
        Assert.Equal("+COM6", Next());

        Volatile.Write(ref broken, true);
        Assert.False(events.TryTake(out _, 1200)); // no list is not an unplugged box
        Volatile.Write(ref plugged, [other]);
        Volatile.Write(ref broken, false);
        Assert.Equal("-COM6", Next());

        string Next()
        {
            Assert.True(events.TryTake(out (string Event, int LooksLate) next, Waiting.LimitMs));
            Assert.Equal(0, next.LooksLate);
            return next.Event;
        }
    }

    [Fact]
    public void A_failing_list_or_handler_does_not_end_the_watcher()
    {
        int lists = 0;
        var seen = new System.Collections.Concurrent.BlockingCollection<string>();
        using var watcher = new BoxWatcher(
            () => Interlocked.Increment(ref lists) == 1 ? throw new InvalidOperationException("list") : [Box], TimeSpan.FromMilliseconds(20));
        watcher.Appeared += _ => throw new InvalidOperationException("handler");
        watcher.Appeared += p => seen.Add(p.Name);
        watcher.Start();

        Assert.True(seen.TryTake(out string? name, Waiting.LimitMs));
        Assert.Equal("COM5", name);
        int before = Volatile.Read(ref lists);
        Waiting.Until(() => Volatile.Read(ref lists) > before + 1); // still looking
    }
}
