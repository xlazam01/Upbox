// SPDX-License-Identifier: GPL-3.0-or-later

using System.Diagnostics;
using Avalonia;
using Avalonia.Controls;
using Avalonia.Headless;
using Avalonia.Input;
using Avalonia.VisualTree;
using UpBox.ControlApp.Tests;
using UpBox.Protocol;
using UpBox.Protocol.Tests;
using Xunit.Sdk;

[assembly: AvaloniaTestApplication(typeof(TestApp))]

namespace UpBox.ControlApp.Tests;

public static class TestApp
{
    /// <summary>Drawing for real needs system libraries that a Linux test runner may not have.</summary>
    public static bool Draws { get; } = OperatingSystem.IsWindows();

    public static AppBuilder BuildAvaloniaApp()
    {
        AppBuilder builder = AppBuilder.Configure<App>().UseHeadless(new() { UseHeadlessDrawing = !Draws });
        return Draws ? builder.UseSkia().WithInterFont() : builder;
    }
}

/// <summary>A test on the UI thread of the headless app that needs the simulator (UPBOX_SIM).</summary>
[XunitTestCaseDiscoverer("Avalonia.Headless.XUnit.AvaloniaUIFactDiscoverer", "Avalonia.Headless.XUnit")] // AvaloniaFact is sealed
public sealed class SimulatorWindowFactAttribute : FactAttribute
{
    public SimulatorWindowFactAttribute()
    {
        if (string.IsNullOrEmpty(Simulator.Program)) Skip = "UPBOX_SIM is not set to the simulator program";
    }
}

/// <summary>A test on the UI thread of the headless app that looks at pixels.</summary>
[XunitTestCaseDiscoverer("Avalonia.Headless.XUnit.AvaloniaUIFactDiscoverer", "Avalonia.Headless.XUnit")] // AvaloniaFact is sealed
public sealed class DrawingFactAttribute : FactAttribute
{
    public DrawingFactAttribute()
    {
        if (!TestApp.Draws) Skip = "draws on Windows only";
    }
}

/// <summary>The real window with the real connection. Nothing is kept on disk unless a folder is given.</summary>
public sealed class Rig : IAsyncDisposable
{
    public Rig(Options? options = null, string? folder = null, Func<BoxTarget, IBoxSession>? open = null, IFlasher? flasher = null, UpdateTiming? updateTiming = null,
        Func<BoxTarget, IBoxSession>? openDirectly = null)
    {
        Log = new(folder);
        Link = new(open ?? OpenSimulator, Log, openDirectly ?? OpenSimulator);
        Preferences = Preferences.Load(folder);
        Shell = new(Link, Log, Preferences, theme => Themes.Apply(Application.Current!, theme), new(name => AskForFile(name), start => AskForFolder(start), path => ShowFolder(path), () => AskForFirmware()),
            ProfileFolder = Path.Combine(folder ?? Path.Combine(Path.GetTempPath(), "upbox-none-" + Guid.NewGuid().ToString("N")), "profiles"),
            flasher ?? new FakeFlasher(), updateTiming);
        Window = new() { DataContext = Shell };
        Window.Show();
        Shell.Start(options ?? new());
    }

    /// <summary>A real box can be plugged into this PC, and no test may touch it (#494).</summary>
    private static IBoxSession OpenSimulator(BoxTarget target) =>
        target.IsSimulator ? target.Open() : throw new InvalidOperationException("A test with a box on USB says itself how to open it: give the rig an open.");

    /// <summary>What the user answers to the question for a file name.</summary>
    public Func<string, Task<ChosenFile?>> AskForFile { get; set; } = _ => Task.FromResult<ChosenFile?>(null);

    /// <summary>What the user answers to the question for a folder.</summary>
    public Func<string, Task<string?>> AskForFolder { get; set; } = _ => Task.FromResult<string?>(null);

    /// <summary>What the user answers to the question for the firmware file.</summary>
    public Func<Task<SourceFile?>> AskForFirmware { get; set; } = () => Task.FromResult<SourceFile?>(null);

    /// <summary>What the file manager does.</summary>
    public Func<string, Task<bool>> ShowFolder { get; set; } = _ => Task.FromResult(true);

    /// <summary>The usual folder of the Rig Profiles, never the one of this user. It does not exist at first.</summary>
    public string ProfileFolder { get; }

    public Log Log { get; }

    public BoxConnection Link { get; }

    public Preferences Preferences { get; }

    public ShellViewModel Shell { get; }

    public MainWindow Window { get; }

    /// <summary>Waits without blocking the UI thread, for what has to come, however long a busy PC takes for it (#494).</summary>
    public static async Task Until(Func<bool> condition, string what)
    {
        var waited = Stopwatch.StartNew();
        while (!condition())
        {
            Assert.True(waited.ElapsedMilliseconds < Waiting.LimitMs, "not within " + Waiting.LimitMs + " ms: " + what);
            await Task.Delay(10);
        }
    }

    public Task UntilConnected() => Until(() => Shell.IsConnected, "connected");

    /// <summary>A click with the mouse on a button that is there and enabled.</summary>
    public void Click(string text)
    {
        Window.UpdateLayout();
        Button button = Window.GetVisualDescendants().OfType<Button>().Single(b => b.IsEffectivelyVisible && b.Content as string == text);
        Assert.True(button.IsEffectivelyEnabled, text + " is disabled");
        Click(button);
    }

    public void Click(Control control)
    {
        // a drop-down list is a window of its own, except where the platform draws it in the same one
        var top = TopLevel.GetTopLevel(control)!;
        Point middle = control.TranslatePoint(new(control.Bounds.Width / 2, control.Bounds.Height / 2), top)!.Value;
        top.MouseDown(middle, MouseButton.Left);
        top.MouseUp(middle, MouseButton.Left);
    }

    public async ValueTask DisposeAsync()
    {
        Window.Close();
        await Link.Disconnect();
    }
}

public class TestAppTests
{
    /// <summary>xunit leaves a test out without a word when it does not find the class that the attribute names.</summary>
    [Theory]
    [InlineData(typeof(SimulatorWindowFactAttribute))]
    [InlineData(typeof(DrawingFactAttribute))]
    public void The_tests_with_an_attribute_of_ours_are_found(Type attribute)
    {
        IList<object?> named = [.. attribute.GetCustomAttributesData().Single(a => a.AttributeType == typeof(XunitTestCaseDiscovererAttribute))
            .ConstructorArguments.Select(a => a.Value)];
        Assert.NotNull(Type.GetType(named[0] + ", " + named[1]));
    }
}
