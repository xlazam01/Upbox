// SPDX-License-Identifier: GPL-3.0-or-later

using Avalonia.Controls;
using Avalonia.Headless.XUnit;
using Avalonia.VisualTree;
using UpBox.Protocol;

namespace UpBox.ControlApp.Tests;

/// <summary>A box that waits in its bootloader after an interrupted update, and bootloaders that cannot be used (#392).</summary>
public class RecoveryTests
{
    private const string Serial = "51AB00000002", Other = "51AB00000003";

    private static readonly UpdateTiming Quick = new(TimeSpan.FromMilliseconds(300), TimeSpan.FromSeconds(60), TimeSpan.FromMilliseconds(100), TimeSpan.FromMilliseconds(20));

    /// <summary>An app that has just been started, with a box that waits in its bootloader. It answers when <see cref="IsBack"/> is set.</summary>
    private sealed class Bench : IAsyncDisposable
    {
        public Bench(Options? options = null, UpdateTiming? timing = null)
        {
            Box.Answers[":32#"] = "UPBOX,BASE1,FW0.2.0,1," + Serial + ",0";
            Box.Answers[":46#"] = "R,10,0,0";
            Box.HangsUp = _ => !IsBack;
            Flasher.Waiting = () => IsBack ? [Other] : [Other, Serial.ToLowerInvariant()];
            Flasher.Write = (_, _) =>
            {
                Assert.True(Flasher.IsReserved);
                IsBack = true;
                return Task.FromResult(true);
            };
            Rig = new(options ?? new(Page: "firmware"), open: _ => BoxSession.ForSimulator(Box.Address), flasher: Flasher, updateTiming: timing ?? Quick);
            Rig.AskForFirmware = () =>
            {
                Asked++;
                return Task.FromResult<SourceFile?>(new("upbox.bin", () => Task.FromResult<Stream>(new MemoryStream(File))));
            };
        }

        public ScriptedBox Box { get; } = new();

        public FakeFlasher Flasher { get; } = new();

        public Rig Rig { get; }

        public byte[] File { get; set; } = UpdateTests.Image("BASE1");

        /// <summary>How often the app has asked for a file.</summary>
        public int Asked { get; private set; }

        public volatile bool IsBack;

        public UpdateViewModel Page => Rig.Shell.Update;

        public string[] Offered => [.. Page.Offers.Select(o => o.Serial)];

        public T Named<T>(string name)
            where T : Control
        {
            Rig.Window.UpdateLayout();
            return Rig.Window.GetVisualDescendants().OfType<T>().Single(c => c.Name == name);
        }

        /// <summary>Clicks the button of this device, and waits for what comes of it.</summary>
        public async Task Finish(string serial = Serial)
        {
            Rig.Window.UpdateLayout();
            Button button = Rig.Window.GetVisualDescendants().OfType<Button>()
                .Single(b => b.Content as string == RecoveryTexts.Finish && b.IsEffectivelyVisible && ((WaitingDevice)b.DataContext!).Serial == serial);
            Assert.True(button.IsEffectivelyEnabled);
            Rig.Click(button);
            await ControlApp.Tests.Rig.Until(() => !Page.Offers.Any(o => o.Finish.IsRunning), "the file");
        }

        public void Confirm()
        {
            Rig.Click(Named<CheckBox>("MineBox"));
            Rig.Click(Named<CheckBox>("DirectBox"));
            Rig.Click(UpdateTexts.UpdateNow);
        }

        public async Task<string> Result()
        {
            await ControlApp.Tests.Rig.Until(() => !Page.IsRunning && Page.Result != "", "the result");
            Assert.False(Flasher.IsReserved);
            Assert.DoesNotContain('"' + UpdateTexts.TryAgain + '"', Page.Result);
            Assert.False(Page.CanTryAgain);
            Assert.True(Page.ChooseFileCommand.CanExecute(null)); // the wrong file can be replaced
            return Page.Result;
        }

        public async ValueTask DisposeAsync()
        {
            await Rig.DisposeAsync();
            Box.Dispose();
        }
    }

    [AvaloniaFact]
    public async Task A_box_that_waits_when_the_app_starts_is_finished_with_the_file_of_the_user()
    {
        await using var bench = new Bench();
        bench.Page.ShowWaiting([Serial]);
        Assert.Contains("can be an UpBox", Assert.Single(bench.Page.Offers).Text);
        Assert.Empty(bench.Flasher.Written);

        await bench.Finish();
        Assert.Contains(Serial, bench.Page.Question);
        Assert.Equal(RecoveryTexts.WhatHappens, bench.Named<TextBlock>("ExplanationText").Text);
        Assert.Contains("BASE1", bench.Page.MineText);
        Assert.Empty(bench.Flasher.Written);
        bench.Confirm();
        Assert.Equal("The update is done. The box runs FW0.2.0.", await bench.Result());
        Assert.False(bench.Page.IsResultBad);

        (string serial, byte[] firmware) = Assert.Single(bench.Flasher.Written); // the other one is left alone
        Assert.Equal(Serial.ToLowerInvariant(), serial);
        Assert.Equal(bench.File, firmware);
        Assert.Empty(bench.Page.Offers); // also before the next look on USB
        Assert.DoesNotContain(":31#", bench.Box.Received);
        Assert.Equal(1, bench.Asked);
    }

    [AvaloniaFact]
    public async Task Nothing_is_written_before_the_user_has_said_that_it_is_the_box_and_how_it_is_connected()
    {
        await using var bench = new Bench();
        bench.Page.ShowWaiting([Serial]);
        await bench.Finish();
        Assert.False(bench.Page.ConfirmCommand.CanExecute(null));
        bench.Rig.Click(bench.Named<CheckBox>("DirectBox"));
        Assert.False(bench.Page.ConfirmCommand.CanExecute(null));
        bench.Rig.Click(bench.Named<CheckBox>("DirectBox"));
        bench.Rig.Click(bench.Named<CheckBox>("MineBox"));
        Assert.False(bench.Page.ConfirmCommand.CanExecute(null));
        bench.Rig.Click(bench.Named<CheckBox>("DirectBox"));
        Assert.True(bench.Page.ConfirmCommand.CanExecute(null));

        bench.Rig.Click(Texts.Cancel);
        await bench.Finish();
        Assert.False(bench.Page.IsMine); // asked anew
        Assert.False(bench.Page.IsDirect);
        Assert.Equal(1, bench.Asked); // the file is still there
        Assert.Empty(bench.Flasher.Written);
    }

    [AvaloniaFact]
    public async Task Of_several_bootloaders_only_the_chosen_one_is_written()
    {
        await using var bench = new Bench();
        bench.Page.ShowWaiting([Other, Serial]);
        Assert.Equal([Other, Serial], bench.Offered);
        await bench.Finish();
        bench.Confirm();
        await bench.Result();
        Assert.Equal(Serial, Assert.Single(bench.Flasher.Written).Serial, ignoreCase: true);
        Assert.Equal([Other], bench.Offered);
    }

    [AvaloniaFact]
    public async Task What_the_user_has_said_about_one_device_does_not_count_for_the_next_one()
    {
        await using var bench = new Bench();
        bench.Page.ShowWaiting([Other, Serial]);
        await bench.Finish(Other);
        bench.Rig.Click(bench.Named<CheckBox>("MineBox"));
        bench.Rig.Click(bench.Named<CheckBox>("DirectBox"));
        Assert.True(bench.Page.ConfirmCommand.CanExecute(null));

        await bench.Finish(Serial);
        Assert.Contains(Serial, bench.Page.Question);
        Assert.False(bench.Named<CheckBox>("MineBox").IsChecked);
        Assert.False(bench.Named<CheckBox>("DirectBox").IsChecked);
        Assert.False(bench.Page.ConfirmCommand.CanExecute(null));
        Assert.Empty(bench.Flasher.Written);
    }

    /// <summary>The chosen one was unplugged after the last look on USB, and another one has no driver: its driver must not be replaced for this.</summary>
    [AvaloniaFact]
    public async Task The_problem_of_another_device_is_not_said_to_be_that_of_the_chosen_one()
    {
        await using var bench = new Bench();
        bench.Page.ShowWaiting([Serial]);
        await bench.Finish();
        (bench.Flasher.Waiting, bench.Flasher.Problem, bench.Flasher.Present) = (() => [], RecoveryTexts.NoDriver, [Other]);
        bench.Confirm();
        Assert.Equal(RecoveryTexts.NotFound(Serial) + " " + RecoveryTexts.AnotherDevice([RecoveryTexts.NoDriver]), await bench.Result());
    }

    /// <summary>Two windows that look at the same moment take each other for one that updates a box.</summary>
    [AvaloniaFact]
    public async Task An_offer_is_withdrawn_only_after_two_looks_in_a_row()
    {
        await using var bench = new Bench();
        bench.Page.ShowWaiting([Serial]);
        bench.Rig.Shell.DismissCommand.Execute(null);
        for (int i = 0; i < 3; i++)
        {
            bench.Flasher.IsReservedElsewhere = true;
            bench.Page.ShowWaiting([Serial]);
            Assert.Equal([Serial], bench.Offered);
            bench.Flasher.IsReservedElsewhere = false;
            bench.Page.ShowWaiting([Serial]);
        }

        Assert.Equal("", bench.Rig.Shell.Notice); // it stays dismissed
        bench.Flasher.IsReservedElsewhere = true;
        bench.Page.ShowWaiting([Serial]);
        bench.Page.ShowWaiting([Serial]);
        Assert.Empty(bench.Offered);
    }

    [AvaloniaTheory]
    [InlineData("Rig", "\"Rig\"")]
    [InlineData("", "An UpBox with this serial number")]
    public async Task A_box_that_was_connected_before_is_named(string name, string text)
    {
        await using var bench = new Bench();
        bench.Rig.Preferences.BoxNames[Serial] = name;
        bench.Page.ShowWaiting([Serial.ToLowerInvariant()]);
        Assert.Contains(text, Assert.Single(bench.Page.Offers).Text);
    }

    /// <summary>The user is on any page when the bootloader appears.</summary>
    [AvaloniaFact]
    public async Task Every_page_says_that_a_bootloader_waits_until_it_is_gone_or_dismissed()
    {
        await using var bench = new Bench(new());
        ShellViewModel shell = bench.Rig.Shell;
        bench.Page.ShowWaiting([Serial]);
        Assert.Equal((RecoveryTexts.Notice, false), (shell.Notice, shell.IsNoticeBad));
        bench.Page.ShowWaiting([]);
        Assert.Equal("", shell.Notice);

        bench.Page.ShowWaiting([Serial]);
        shell.DismissCommand.Execute(null);
        bench.Page.ShowWaiting([Serial]);
        Assert.Equal("", shell.Notice); // not again and again
        Assert.Single(bench.Page.Offers);
    }

    /// <summary>dfu-util opens each bootloader, and another program can be writing to it.</summary>
    [AvaloniaFact]
    public async Task No_bootloader_is_opened_before_the_user_has_confirmed()
    {
        await using var bench = new Bench();
        for (int i = 0; i < 5; i++) bench.Page.ShowWaiting([Serial]);
        await bench.Finish();
        Assert.Equal(0, bench.Flasher.Looks);
        bench.Confirm();
        await bench.Result();
        Assert.NotEqual(0, bench.Flasher.Looks);
    }

    [AvaloniaFact]
    public async Task A_message_that_is_there_already_comes_first()
    {
        await using var bench = new Bench(new(Problem: "wrong"));
        bench.Page.ShowWaiting([Serial]);
        Assert.Equal("wrong", bench.Rig.Shell.Notice);
        bench.Rig.Shell.DismissCommand.Execute(null);
        Assert.Equal((RecoveryTexts.Notice, false), (bench.Rig.Shell.Notice, bench.Rig.Shell.IsNoticeBad));
    }

    /// <summary>After a power cut the box can start its bootloader once more although the firmware is complete.</summary>
    [AvaloniaFact]
    public async Task A_box_that_starts_only_after_12_V_and_USB_were_away_is_said_to_need_that_and_is_checked_then()
    {
        await using var bench = new Bench(timing: Quick with { Back = TimeSpan.FromMilliseconds(100) });
        bench.Flasher.Write = (_, _) => Task.FromResult(true);
        bench.Page.ShowWaiting([Serial]);
        await bench.Finish();
        bench.Confirm();
        Assert.Equal(RecoveryTexts.NotBack(Serial), await bench.Result());
        Assert.Contains("disconnect 12 V and USB", bench.Page.Result);
        bench.Page.ShowWaiting([Serial]); // still in its bootloader
        Assert.Equal([Serial], bench.Offered);

        bench.Page.ShowWaiting([]);
        bench.IsBack = true;
        await Rig.Until(() => bench.Page.Result == "The update is done. The box runs FW0.2.0.", "the check");
        Assert.Single(bench.Flasher.Written);
    }

    [AvaloniaTheory]
    [InlineData(RecoveryTexts.NoDriver)]
    [InlineData(RecoveryTexts.NoPermission)]
    [InlineData(RecoveryTexts.InUse)]
    public async Task A_bootloader_that_cannot_be_used_is_said_with_the_solution_and_offered_again(string problem)
    {
        await using var bench = new Bench(timing: Quick with { Bootloader = TimeSpan.FromHours(1) }); // it is there, so there is nothing to wait for
        Func<string[]> waiting = bench.Flasher.Waiting;
        (bench.Flasher.Waiting, bench.Flasher.Problem) = (() => [Other], problem);
        bench.Page.ShowWaiting([Serial]);
        await bench.Finish();
        bench.Confirm();
        Assert.Equal(problem + " " + RecoveryTexts.NothingWritten, await bench.Result());
        Assert.True(bench.Page.IsResultBad);
        Assert.Empty(bench.Flasher.Written);
        Assert.Null(bench.Rig.Link.Target); // no box was given up for it

        (bench.Flasher.Waiting, bench.Flasher.Problem) = (waiting, null);
        await bench.Finish();
        bench.Confirm();
        Assert.Contains("The update is done", await bench.Result());
    }

    [AvaloniaFact]
    public async Task A_box_that_is_unplugged_in_the_middle_can_be_finished_when_it_is_back()
    {
        await using var bench = new Bench();
        Func<string, IProgress<int>, Task<bool>> write = bench.Flasher.Write;
        bench.Flasher.Write = (_, _) => Task.FromResult(false);
        bench.Page.ShowWaiting([Serial]);
        await bench.Finish();
        bench.Confirm();
        Assert.Equal(RecoveryTexts.NotWritten(Serial), await bench.Result());
        bench.Page.ShowWaiting([]);
        Assert.Empty(bench.Page.Offers);

        bench.Page.ShowWaiting([Serial]);
        bench.Flasher.Write = write;
        await bench.Finish();
        bench.Confirm();
        Assert.Contains("The update is done", await bench.Result());
    }

    [AvaloniaFact]
    public async Task A_bootloader_that_is_gone_is_not_asked_about_and_not_written()
    {
        await using var bench = new Bench();
        bench.Page.ShowWaiting([Serial]);
        await bench.Finish();
        bench.Page.ShowWaiting([Other]);
        Assert.Equal("", bench.Page.Question);

        bench.Page.ShowWaiting([Serial]); // the next look on USB has not come yet
        bench.Flasher.Waiting = () => [Other];
        await bench.Finish();
        bench.Confirm();
        Assert.Equal(RecoveryTexts.NotFound(Serial), await bench.Result());
        Assert.Empty(bench.Flasher.Written);
    }

    [AvaloniaTheory]
    [InlineData(null)]
    [InlineData("cut")]
    public async Task A_wrong_file_is_refused_and_another_one_can_be_chosen(string? fault)
    {
        await using var bench = new Bench();
        byte[] good = bench.File;
        bench.File = fault == null ? UpdateTests.Image(null) : good[..0x900];
        bench.Page.ShowWaiting([Serial]);
        await bench.Finish();
        Assert.True(bench.Page.IsFileBad);
        Assert.Equal("", bench.Page.Question);

        bench.File = good;
        await bench.Finish();
        Assert.NotEqual("", bench.Page.Question);
        Assert.Equal(2, bench.Asked);
    }

    /// <summary>The other box stays connected until the firmware is written.</summary>
    [AvaloniaFact]
    public async Task A_box_that_is_connected_meanwhile_is_not_asked_about_the_file()
    {
        await using var bench = new Bench(new(BoxTarget.Usb(Other), "firmware"));
        bench.IsBack = true;
        bench.Box.Answers[":32#"] = "UPBOX,BASE2,FW0.1.0,1," + Other + ",0";
        await bench.Rig.UntilConnected();
        bench.Flasher.Waiting = () => [Serial];
        BoxTarget? during = null;
        bench.Flasher.Write = (_, _) =>
        {
            during = bench.Rig.Link.Target;
            bench.Box.Answers[":32#"] = "UPBOX,BASE1,FW0.2.0,1," + Serial + ",0";
            return Task.FromResult(true);
        };
        bench.Page.ShowWaiting([Serial]);
        await bench.Finish();
        bench.Confirm();
        Assert.Equal("The update is done. The box runs FW0.2.0.", await bench.Result());
        Assert.Equal(BoxTarget.Usb(Other), during);
        Assert.Equal(BoxTarget.Usb(Serial), bench.Rig.Link.Target);
    }

    [AvaloniaFact]
    public async Task The_bootloader_of_an_update_that_runs_is_not_offered()
    {
        await using var bench = new Bench();
        var end = new TaskCompletionSource<bool>();
        bench.Flasher.Write = (_, _) => end.Task;
        bench.Page.ShowWaiting([Serial]);
        await bench.Finish();
        bench.Confirm();
        await Rig.Until(() => bench.Page.IsWriting && !bench.Flasher.Written.IsEmpty, "the write");
        bench.Page.ShowWaiting([Serial]);
        Assert.Empty(bench.Page.Offers);
        Assert.Equal("", bench.Rig.Shell.Notice);
        end.SetResult(false);
        await bench.Result();
        Assert.Equal([Serial], bench.Offered);
    }

    [AvaloniaFact]
    public async Task What_another_window_of_the_app_is_writing_is_not_offered()
    {
        await using var bench = new Bench();
        bench.Flasher.IsReservedElsewhere = true;
        bench.Page.ShowWaiting([Serial]);
        Assert.Empty(bench.Page.Offers);
        Assert.Equal("", bench.Rig.Shell.Notice);

        bench.Flasher.IsReservedElsewhere = false; // the other window was closed in the middle
        bench.Page.ShowWaiting([Serial]);
        await bench.Finish();
        bench.Flasher.IsReservedElsewhere = true;
        bench.Confirm();
        Assert.Equal(RecoveryTexts.OtherWindow, await bench.Result());
        Assert.Empty(bench.Flasher.Written);
    }
}
