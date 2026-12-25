// SPDX-License-Identifier: GPL-3.0-or-later

using Avalonia.Headless.XUnit;
using UpBox.Protocol;
using Xunit.Sdk;

namespace UpBox.ControlApp.Tests;

/// <summary>
/// A test with the UpBox ASCOM Driver that is registered on this PC. Skipped unless <c>tools/check-driver.ps1</c> runs
/// it, which sets the driver to a simulator at the address in UPBOX_DRIVER and back again.
/// </summary>
[XunitTestCaseDiscoverer("Avalonia.Headless.XUnit.AvaloniaUIFactDiscoverer", "Avalonia.Headless.XUnit")] // AvaloniaFact is sealed
public sealed class RegisteredDriverFactAttribute : FactAttribute
{
    public RegisteredDriverFactAttribute()
    {
        if (string.IsNullOrEmpty(RegisteredDriverTests.Address)) Skip = "UPBOX_DRIVER is not set, see tools/check-driver.ps1";
    }
}

/// <summary>The app as the setup dialog of the driver starts it, beside another COM program (#418).</summary>
public class RegisteredDriverTests
{
    public static string? Address { get; } = Environment.GetEnvironmentVariable("UPBOX_DRIVER");

    [RegisteredDriverFact]
    public async Task The_app_uses_the_box_together_with_another_program()
    {
        using var simulator = new Protocol.Tests.Simulator("--port " + Address!.Split(':')[^1]);
        Assert.True(Route.IsThroughDriver(BoxTarget.Simulator(Address!), AscomDriver.Setup, () => []), "the driver is not set to the simulator, it would open the real box");
        var nina = new AscomDriver();
        try
        {
            await Task.Run(nina.Connect);
            await Rig.Until(() => !nina.Connecting, "the other program", 20000);
            await using (var rig = new Rig(Options.Parse(["--address", Address, "--page", "status"]), open: Route.Open))
            {
                await rig.UntilConnected();
                await Rig.Until(() => rig.Link.IsShared, "the other program is seen");
                Assert.Equal(Texts.ConnectedOn(Address, rig.Link.Snapshot!.Driver), rig.Shell.Connection);
                Assert.Equal(Texts.PowerOn, rig.Shell.Power);

                // a short on Power Output 2, and the app clears the fault
                Assert.True((await rig.Link.ExecuteAsync(":61,2,1#")).IsDone);
                var status = (StatusViewModel)rig.Shell.SelectedPage;
                simulator.Tell("short 2");
                await Rig.Until(() => status.HasFaults, "the fault");
                simulator.Tell("load 2 800");
                await Task.Delay(300);
                CommandResult cleared = await rig.Link.ExecuteAsync(":62,2#");
                Assert.True(cleared.IsDone, cleared.Message);
                await Rig.Until(() => !status.HasFaults, "no fault");

                // a setting changed in one program shows up in the other
                await rig.Link.ExecuteAsync(":52,po.2.name,Mount#");
                Assert.Contains("Mount", await Task.Run(() => nina.Action("UpBox:Raw", ":51,po.2.name#")));

                Assert.Equal(CommandOutcome.NotSent, (await rig.Link.ExecuteAsync(":31#")).Outcome);
                Assert.Contains("\"devices\": 2", await Task.Run(() => nina.Action("UpBox:Snapshot", "")));

                // alone, it leaves the driver and opens the port itself
                await Task.Run(nina.Disconnect);
                await Rig.Until(() => rig.Link.Snapshot?.Driver is { OtherDevices: 0 }, "alone");
                CommandResult update = await rig.Link.ExecuteAsync(":31#");
                Assert.NotEqual(CommandOutcome.NotSent, update.Outcome);
                Assert.Contains(rig.Log.Lines, l => l.Contains(":31#"));
                if (update.IsDone) await Rig.Until(() => rig.Link.Snapshot is { IsConnected: true, Driver: null }, "directly", 20000);
            }
        }
        finally { nina.Dispose(); }
    }
}
