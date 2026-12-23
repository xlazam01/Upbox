// SPDX-License-Identifier: GPL-3.0-or-later

using System.Collections.ObjectModel;
using CommunityToolkit.Mvvm.ComponentModel;
using CommunityToolkit.Mvvm.Input;
using UpBox.Protocol;

namespace UpBox.ControlApp;

/// <summary>
/// The list of boxes: all that are plugged in, and the chosen one also while it is away. OpenWheel and AstroUniBoard
/// share the USB ID and can be in the list too; connecting then says so (HS-01).
/// </summary>
public sealed partial class BoxesViewModel : Page
{
    private readonly BoxConnection connection;
    private readonly Preferences preferences;
    private readonly List<UsbPort> ports = [];

    public BoxesViewModel(BoxConnection connection, Preferences preferences)
        : base("boxes", Texts.BoxesPage)
    {
        this.connection = connection;
        this.preferences = preferences;
        connection.Changed += Refresh;
    }

    public ObservableCollection<BoxEntry> Boxes { get; } = [];

    [ObservableProperty]
    public partial bool IsEmpty { get; private set; } = true;

    public void Appeared(UsbPort port)
    {
        ports.Add(port);
        Refresh();
    }

    public void Disappeared(UsbPort port)
    {
        ports.Remove(port);
        Refresh();
    }

    internal void Refresh()
    {
        // An UpBox always has a serial number, and without one there is nothing to remember it by.
        var wanted = ports.Where(p => !string.IsNullOrEmpty(p.Serial))
            .Select(p => (Target: BoxTarget.Usb(p.Serial!), Port: (string?)p.Name))
            .DistinctBy(b => b.Target).ToList();
        if (connection.Target is { } chosen && wanted.All(b => b.Target != chosen)) wanted.Add((chosen, chosen.IsSimulator ? chosen.Key : null));

        // Entries stay the same objects, so that a click is not lost when something else changes.
        foreach (BoxEntry gone in Boxes.Where(b => wanted.All(w => w.Target != b.Target)).ToList()) Boxes.Remove(gone);
        foreach ((BoxTarget target, string? port) in wanted)
        {
            BoxEntry? entry = Boxes.FirstOrDefault(b => b.Target == target);
            if (entry == null) Boxes.Add(entry = new(target, connection));
            entry.Show(preferences.BoxNames.GetValueOrDefault(target.Key), port);
        }

        IsEmpty = Boxes.Count == 0;
    }
}

public sealed partial class BoxEntry(BoxTarget target, BoxConnection connection) : ObservableObject
{
    public BoxTarget Target { get; } = target;

    [ObservableProperty]
    public partial string Name { get; private set; } = "";

    [ObservableProperty]
    public partial string Detail { get; private set; } = "";

    /// <summary>The box the app is connected to, or tries to reach.</summary>
    [ObservableProperty]
    public partial bool IsChosen { get; private set; }

    [ObservableProperty]
    public partial string Action { get; private set; } = Texts.Connect;

    internal void Show(string? name, string? port)
    {
        IsChosen = connection.Target == Target && connection.IsWanted;
        Action = IsChosen ? Texts.Disconnect : Texts.Connect;
        Name = !string.IsNullOrEmpty(name) ? name : Target.IsSimulator ? Texts.Simulator : Texts.UnnamedBox;

        BoxIdentity? identity = connection.Target == Target ? connection.Snapshot?.Identity : null;
        string? serial = Target.IsSimulator ? identity?.Serial : Target.Key;
        Detail = string.Join(" · ", new[]
        {
            serial == null ? null : Texts.Serial(serial), port ?? Texts.NotPluggedIn, identity == null ? null : Texts.Firmware(identity),
        }.OfType<string>());
    }

    [RelayCommand]
    private void Toggle()
    {
        if (IsChosen) _ = connection.Disconnect();
        else connection.Connect(Target);
    }
}
