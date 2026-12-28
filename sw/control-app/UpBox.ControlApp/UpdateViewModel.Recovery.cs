// SPDX-License-Identifier: GPL-3.0-or-later

using System.Collections.ObjectModel;
using CommunityToolkit.Mvvm.ComponentModel;
using CommunityToolkit.Mvvm.Input;
using UpBox.Protocol;

namespace UpBox.ControlApp;

/// <summary>A device in the bootloader, with the offer to write firmware to it.</summary>
public sealed record WaitingDevice(string Serial, string Text, IAsyncRelayCommand Finish);

public sealed partial class UpdateViewModel
{
    /// <summary>Empty while this or another window of the app updates a box, because its bootloader is no interrupted update.</summary>
    public ObservableCollection<WaitingDevice> Offers { get; } = [];

    private IReadOnlyList<string> waiting = [];
    private int takenLooks; // in a row that found another window updating a box

    /// <summary>Raised when <see cref="Offers"/> gets its first entry (true) or has lost the last one.</summary>
    public event Action<bool>? Offered;

    /// <summary>The user says what the app cannot see.</summary>
    [ObservableProperty]
    [NotifyCanExecuteChangedFor(nameof(ConfirmCommand))]
    public partial bool IsMine { get; set; }

    /// <summary>Empty if the app knows the box.</summary>
    [ObservableProperty]
    public partial string MineText { get; private set; } = "";

    [ObservableProperty]
    public partial string Explanation { get; private set; } = UpdateTexts.WhatHappens;

    /// <param name="serials">Of the devices that wait in the bootloader. Tell it again and again.</param>
    public void ShowWaiting(IReadOnlyList<string> serials)
    {
        waiting = serials;
        if (IsRunning || waiting.Count == 0) takenLooks = 0; // the lock is the one of this window, or it does not matter
        else
        {
            using IDisposable? reserved = flasher.Reserve();
            takenLooks = reserved == null ? takenLooks + 1 : 0;
        }

        if (asked is { IsRecovery: true } job && !waiting.Any(s => IsSame(s, job.Target.Key))) Cancel(); // it was about this one
        RefreshOffers();
    }

    private static bool IsSame(string serial, string other) => serial.Equals(other, StringComparison.OrdinalIgnoreCase);

    private void RefreshOffers()
    {
        if (IsUnfinished && asked is { IsRecovery: true })
        {
            Cancel(); // "Try again" comes first. This comes back here
            return;
        }

        // Another window that looks at the same moment has the lock too, so one look that finds it taken withdraws nothing, but it offers nothing new either.
        // Entries stay the same objects, so that a click is not lost when something else changes.
        string[] offered = IsRunning || IsUnfinished || takenLooks > 1 ? [] : [.. waiting.Where(s => takenLooks == 0 || Offers.Any(o => IsSame(s, o.Serial)))];
        bool wasEmpty = Offers.Count == 0;
        foreach (WaitingDevice gone in Offers.Where(o => !offered.Any(s => IsSame(s, o.Serial))).ToList()) Offers.Remove(gone);
        foreach (string serial in offered.Where(s => !Offers.Any(o => IsSame(s, o.Serial))))
        {
            string? name = preferences.BoxNames.GetValueOrDefault(BoxTarget.Usb(serial).Key);
            Offers.Add(new(serial, RecoveryTexts.Offer(serial, name), new AsyncRelayCommand(() => FinishAsync(serial))));
        }

        if (wasEmpty != (Offers.Count == 0)) Offered?.Invoke(wasEmpty);
    }

    /// <summary>Asks for the file, if there is none that fits, and then whether to write it.</summary>
    private async Task FinishAsync(string serial)
    {
        if (!FirmwareFits()) await ChooseFileAsync();
        if (!FirmwareFits() || !Offers.Any(o => IsSame(o.Serial, serial))) return;
        Show("", bad: false);
        asked = new(BoxTarget.Usb(serial), "", content!, IsThroughDriver: false) { IsRecovery = true };
        (IsDirect, IsMine, UnsavedWarning) = (false, false, "");
        (Explanation, MineText) = (RecoveryTexts.WhatHappens, RecoveryTexts.IsMine(FirmwareFile.Check(content!, null).Model!));
        Question = RecoveryTexts.Question(FileName, serial);
        Tell();
    }

    /// <summary>For any box: the one in the bootloader cannot be asked for its model.</summary>
    private bool FirmwareFits() => content != null && FirmwareFile.Check(content, null).Fits;

    /// <summary>Another window has it for a moment also when it only looks whether it may offer something.</summary>
    private async Task<IDisposable?> ReserveAsync()
    {
        for (int i = 0; i < 10; i++)
        {
            if (flasher.Reserve() is { } reserved) return reserved;
            await Task.Delay(20);
        }

        return null;
    }
}
