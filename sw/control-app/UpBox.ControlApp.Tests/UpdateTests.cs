// SPDX-License-Identifier: GPL-3.0-or-later

using System.Text;
using Avalonia.Controls;
using Avalonia.Headless.XUnit;
using Avalonia.VisualTree;
using UpBox.Protocol;

namespace UpBox.ControlApp.Tests;

/// <summary>The firmware update of a box (#391), without USB and without dfu-util.</summary>
public class UpdateTests
{
    private const string Serial = "51AB00000002", Other = "51AB00000003";

    private static readonly UpdateTiming Quick = new(TimeSpan.FromMilliseconds(300), TimeSpan.FromSeconds(60), TimeSpan.FromSeconds(60), TimeSpan.FromMilliseconds(20));

    /// <summary>A box that disappears with <c>:31#</c> and comes back when <see cref="IsBack"/> is set.</summary>
    private sealed class Bench : IAsyncDisposable
    {
        public Bench(string? model = "BASE1", UpdateTiming? timing = null, Func<BoxTarget, IBoxSession>? open = null, Action<string>? makeDriver = null, bool isSilent = false)
        {
            Box.Silent = isSilent; // before the app connects
            makeDriver?.Invoke(Box.Address);
            Box.Answers[":31#"] = "OK";
            Box.Answers[":46#"] = "R,10,0,0";
            Box.HangsUp = command => command != ":31#" && IsInBootloader;
            Flasher.Waiting = () => IsInBootloader ? [Other, Serial.ToLowerInvariant()] : [Other];
            Flasher.Write = (_, _) =>
            {
                Box.Answers[":32#"] = "UPBOX,BASE1,FW0.2.0,1," + Serial + ",0";
                IsBack = true;
                return Task.FromResult(true);
            };
            Rig = new(new(BoxTarget.Usb(Serial), "firmware"), open: open ?? (_ => BoxSession.ForSimulator(Box.Address)), flasher: Flasher, updateTiming: timing ?? Quick,
                openDirectly: _ => BoxSession.ForSimulator(Box.Address));
            File = Image(model);
            Rig.AskForFirmware = () => Task.FromResult<SourceFile?>(new("upbox.bin", () => Task.FromResult<Stream>(new MemoryStream(File))));
        }

        public ScriptedBox Box { get; } = new();

        public FakeFlasher Flasher { get; } = new();

        public Rig Rig { get; }

        public byte[] File { get; set; }

        public volatile bool IsBack;

        public UpdateViewModel Page => (UpdateViewModel)Rig.Shell.SelectedPage;

        public bool IsInBootloader => !IsBack && Box.Received.Contains(":31#");

        public string[] Changes => [.. Box.Received.Where(c => !CommandInfo.IsQuestion(c))];

        public T Named<T>(string name)
            where T : Control
        {
            Rig.Window.UpdateLayout();
            return Rig.Window.GetVisualDescendants().OfType<T>().Single(c => c.Name == name);
        }

        public async Task Ask()
        {
            await Rig.UntilConnected();
            await Page.ChooseFileCommand.ExecuteAsync(null);
            Rig.Click(UpdateTexts.Update);
        }

        public async Task Start()
        {
            await Ask();
            Page.IsDirect = true;
            Rig.Click(UpdateTexts.UpdateNow);
        }

        public async Task<string> Result()
        {
            await ControlApp.Tests.Rig.Until(() => !Page.IsRunning && Page.Result != "", "the result");
            string text = Page.Result;
            CheckButtons();
            return text;
        }

        /// <summary>For a text that the news from the box brings: the page hears it later than the connection knows it.</summary>
        public async Task Shows(string text)
        {
            await ControlApp.Tests.Rig.Until(() => Page.Result == text, text);
            CheckButtons();
        }

        /// <summary>A text names a button exactly when it is there and works. For every way in which an update can end.</summary>
        public void CheckButtons()
        {
            Rig.Window.UpdateLayout();
            bool Works(string button) => Rig.Window.GetVisualDescendants().OfType<Button>().Any(b => b.Content as string == button && b.IsEffectivelyVisible && b.IsEffectivelyEnabled);
            Assert.True(Page.Result.Contains('"' + UpdateTexts.TryAgain + '"') == Works(UpdateTexts.TryAgain), "Try again: " + Page.Result);
            if (Page.Result.Contains('"' + UpdateTexts.Update + '"')) Assert.True(Works(UpdateTexts.Update), "Update firmware: " + Page.Result);
            Assert.False(Works(UpdateTexts.TryAgain) && Works(UpdateTexts.ChooseFile), "another file could be chosen, but the old one would be written");
        }

        public async ValueTask DisposeAsync()
        {
            await Rig.DisposeAsync();
            Box.Dispose();
        }
    }

    /// <summary>Laid out like a real file. FirmwareFileTests has the details.</summary>
    internal static byte[] Image(string? model)
    {
        var file = new byte[0x1000];
        void Put(int at, uint word) => BitConverter.GetBytes(word).CopyTo(file, at);
        Put(0, 0x20024000);
        Put(4, 0x08000401);
        Put(0x43C, 0x20000000);
        Put(0x440, 0x20000100);
        Put(0x444, 0x08000F00);
        if (model != null) Encoding.ASCII.GetBytes("UPBOX-IMG:" + model + ";").CopyTo(file, 0x800);
        return file;
    }

    [AvaloniaFact]
    public async Task An_update_writes_the_chosen_box_and_shows_both_versions()
    {
        await using var bench = new Bench();
        await bench.Start();
        Assert.Equal(UpdateTexts.Done("FW0.1.0", "FW0.2.0"), await bench.Result());
        Assert.False(bench.Page.IsResultBad);
        Assert.Contains("software", bench.Named<SelectableTextBlock>("LastStartText").Text);

        // the other box in its bootloader is left alone (#391), and the serial number is spelt as the bootloader does
        (string serial, byte[] firmware) = Assert.Single(bench.Flasher.Written);
        Assert.Equal(Serial.ToLowerInvariant(), serial);
        Assert.Equal(bench.File, firmware);
        Assert.Equal([":31#"], bench.Changes);
    }

    [AvaloniaFact]
    public async Task Nothing_is_sent_before_the_user_has_confirmed_the_direct_connection()
    {
        await using var bench = new Bench();
        await bench.Ask();
        Assert.Contains(Serial, bench.Page.Question);
        Assert.True(bench.Named<Border>("QuestionPanel").IsEffectivelyVisible);
        Assert.Contains("hub that is powered by this box can fail", bench.Named<TextBlock>("HubText").Text);
        Assert.False(bench.Page.ConfirmCommand.CanExecute(null));
        bench.Rig.Click(bench.Named<CheckBox>("DirectBox"));
        Assert.True(bench.Page.ConfirmCommand.CanExecute(null));

        bench.Rig.Click(Texts.Cancel);
        Assert.False(bench.Named<Border>("QuestionPanel").IsEffectivelyVisible);
        bench.Rig.Click(UpdateTexts.Update);
        Assert.False(bench.Page.IsDirect); // asked anew
        Assert.Empty(bench.Changes);
    }

    [AvaloniaTheory]
    [InlineData("S,1,0,1,0", "")]
    [InlineData("S,1,0,41,0", UpdateTexts.Unsaved)]
    public async Task Settings_that_would_be_lost_are_named(string status, string warning)
    {
        await using var bench = new Bench();
        bench.Box.Answers[":33#"] = status;
        await Rig.Until(() => bench.Rig.Link.Snapshot?.Get(Polls.Status)?.Value != null, "the status");
        await bench.Ask();
        Assert.Equal(warning, bench.Page.UnsavedWarning);
    }

    [AvaloniaTheory]
    [InlineData("R,20,6,1", "S,1,0,1,0")]
    [InlineData("ERR,10", "S,1,0,20,0")]
    public async Task Safe_mode_after_the_update_is_a_failed_update(string reset, string status)
    {
        await using var bench = new Bench();
        Func<string, IProgress<int>, Task<bool>> write = bench.Flasher.Write;
        bench.Flasher.Write = (serial, progress) =>
        {
            bench.Box.Answers[":46#"] = reset;
            bench.Box.Answers[":33#"] = status;
            return write(serial, progress);
        };
        await bench.Start();
        Assert.Equal(UpdateTexts.SafeMode("FW0.1.0", "FW0.2.0"), await bench.Result());
        Assert.True(bench.Page.IsResultBad);
    }

    /// <summary>The new firmware hangs only after the page has said "done", and the watchdog restarts the box.</summary>
    [AvaloniaTheory]
    [InlineData(false)]
    [InlineData(true)]
    public async Task Safe_mode_soon_after_the_update_makes_it_a_failed_one(bool isThroughDriver)
    {
        FakeDriver? driver = null;
        await using var bench = new Bench(open: isThroughDriver ? target => driver!.Open(target) : null, makeDriver: address => driver = new(address));
        await bench.Start();
        Assert.Equal(UpdateTexts.Done("FW0.1.0", "FW0.2.0"), await bench.Result());

        bench.Box.HangsUp = _ => true;
        await Rig.Until(() => bench.Rig.Link.Snapshot is not { IsConnected: true }, "the hang");
        bench.Box.Answers[":46#"] = "R,20,6,1";
        bench.Box.Answers[":33#"] = "S,1,0,20,0";
        bench.Box.HangsUp = _ => false;
        await bench.Shows(UpdateTexts.SafeMode("FW0.1.0", "FW0.2.0"));
        Assert.True(bench.Page.IsResultBad);
        Assert.Contains("watchdog", bench.Named<SelectableTextBlock>("LastStartText").Text);
    }

    [AvaloniaFact]
    public async Task The_next_update_need_not_wait_until_the_box_has_been_watched()
    {
        await using var bench = new Bench();
        await bench.Start();
        Assert.Equal(UpdateTexts.Done("FW0.1.0", "FW0.2.0"), await bench.Result());
        bench.Flasher.Waiting = () => [Serial.ToLowerInvariant()];
        bench.Rig.Click(UpdateTexts.Update);
        bench.Page.IsDirect = true;
        bench.Rig.Click(UpdateTexts.UpdateNow);
        Assert.Equal(UpdateTexts.Done("FW0.2.0", "FW0.2.0"), await bench.Result());
        Assert.Equal(2, bench.Flasher.Written.Count);
    }

    [AvaloniaFact]
    public async Task A_box_that_does_not_tell_about_safe_mode_is_not_called_updated()
    {
        await using var bench = new Bench();
        bench.Box.Answers[":46#"] = "ERR,10";
        await bench.Start();
        Assert.Equal(UpdateTexts.NotChecked("FW0.1.0", "FW0.2.0"), await bench.Result());
        Assert.True(bench.Page.IsResultBad);
    }

    [AvaloniaTheory]
    [InlineData("BASE2")]
    [InlineData(null)]
    public async Task A_file_for_something_else_cannot_be_written(string? model)
    {
        await using var bench = new Bench(model);
        await bench.Rig.UntilConnected();
        await bench.Page.ChooseFileCommand.ExecuteAsync(null);
        Assert.True(bench.Page.IsFileBad);
        Assert.False(bench.Page.UpdateCommand.CanExecute(null));
    }

    [AvaloniaFact]
    public async Task A_file_chosen_before_the_box_is_connected_is_checked_against_it_then()
    {
        await using var bench = new Bench("BASE2", isSilent: true);
        await bench.Page.ChooseFileCommand.ExecuteAsync(null);
        Assert.Equal((UpdateTexts.FileNotChecked, false), (bench.Page.FileText, bench.Page.IsFileBad));
        bench.Box.Silent = false;
        await bench.Rig.UntilConnected();
        Assert.True(bench.Page.IsFileBad);
    }

    [AvaloniaTheory]
    [InlineData("ERR,8", UpdateTexts.Moves)]
    [InlineData("ERR,10", "This firmware does not know the command. Update the firmware.")]
    public async Task A_refusal_changes_nothing(string answer, string text)
    {
        await using var bench = new Bench();
        bench.Box.HangsUp = _ => false;
        bench.Box.Answers[":31#"] = answer;
        await bench.Start();
        Assert.Equal(text, await bench.Result());
        Assert.Empty(bench.Flasher.Written);
        Assert.False(bench.Page.CanTryAgain);
        Assert.True(bench.Page.UpdateCommand.CanExecute(null));
    }

    [AvaloniaFact]
    public async Task Without_dfu_util_the_box_stays_as_it_is()
    {
        await using var bench = new Bench();
        bench.Flasher.Waiting = () => throw new FlasherException(UpdateTexts.NoDfuUtil);
        await bench.Start();
        Assert.Equal(UpdateTexts.NoDfuUtil, await bench.Result());
        Assert.Empty(bench.Changes);
    }

    [AvaloniaFact]
    public async Task A_bootloader_that_does_not_appear_can_be_looked_for_again()
    {
        await using var bench = new Bench();
        Func<string[]> waiting = bench.Flasher.Waiting;
        bench.Flasher.Waiting = () => [Other];
        await bench.Start();
        await bench.Shows(UpdateTexts.NoBootloader(Serial));
        Assert.Empty(bench.Flasher.Written);

        bench.Flasher.Waiting = waiting;
        bench.Rig.Click(UpdateTexts.TryAgain);
        Assert.Equal(UpdateTexts.Done("FW0.1.0", "FW0.2.0"), await bench.Result());
        Assert.Equal([":31#"], bench.Changes); // sent once
    }

    [AvaloniaFact]
    public async Task A_write_that_fails_can_be_repeated()
    {
        await using var bench = new Bench();
        Func<string, IProgress<int>, Task<bool>> write = bench.Flasher.Write;
        bench.Flasher.Write = (_, _) => Task.FromResult(false);
        await bench.Start();
        Assert.Equal(UpdateTexts.NotWritten(Serial), await bench.Result());

        bench.Flasher.Write = write;
        bench.Rig.Click(UpdateTexts.TryAgain);
        Assert.Equal(UpdateTexts.Done("FW0.1.0", "FW0.2.0"), await bench.Result());
        Assert.False(bench.Page.CanTryAgain);
    }

    /// <summary>A box in its bootloader has no serial port, so after this it is not in the list of boxes either.</summary>
    [AvaloniaTheory]
    [InlineData(false)]
    [InlineData(true)]
    public async Task A_failed_write_can_be_repeated_after_the_user_has_disconnected(bool isOtherConnected)
    {
        using var other = new ScriptedBox { Answers = { [":32#"] = "UPBOX,BASE1,FW0.1.0,1," + Other + ",0" } };
        string own = "";
        await using var bench = new Bench(open: target => BoxSession.ForSimulator(target.Key == Other ? other.Address : own), makeDriver: address => own = address);
        Func<string, IProgress<int>, Task<bool>> write = bench.Flasher.Write;
        bench.Flasher.Write = (_, _) => Task.FromResult(false);
        await bench.Start();
        await bench.Result();
        await bench.Rig.Link.Disconnect();
        if (isOtherConnected)
        {
            bench.Rig.Link.Connect(BoxTarget.Usb(Other));
            await bench.Rig.UntilConnected();
        }

        Assert.Equal(UpdateTexts.NotWritten(Serial), await bench.Result()); // it names its box
        Assert.False(bench.Page.UpdateCommand.CanExecute(null));

        bench.Flasher.Write = write;
        bench.Rig.Click(UpdateTexts.TryAgain);
        Assert.Equal(UpdateTexts.Done("FW0.1.0", "FW0.2.0"), await bench.Result());
        Assert.Equal([":31#"], bench.Changes);
        Assert.DoesNotContain(":31#", other.Received);
        Assert.All(bench.Flasher.Written, w => Assert.Equal(Serial.ToLowerInvariant(), w.Serial));
    }

    [AvaloniaFact]
    public async Task A_box_without_firmware_is_not_said_to_have_its_old_one()
    {
        await using var bench = new Bench();
        bench.Flasher.Write = (_, _) => Task.FromResult(false);
        await bench.Start();
        await bench.Result();
        bench.Flasher.Waiting = () => [];
        bench.Rig.Click(UpdateTexts.TryAgain);
        Assert.Equal(UpdateTexts.NoBootloaderAgain(Serial), await bench.Result());
    }

    [AvaloniaFact]
    public async Task A_box_that_goes_on_with_its_firmware_can_be_updated_again()
    {
        await using var bench = new Bench();
        bench.Box.HangsUp = _ => false;
        bench.Flasher.Waiting = () => [Other];
        await bench.Start();
        await bench.Shows(UpdateTexts.Runs(Serial, "FW0.1.0"));

        bench.Box.HangsUp = _ => true; // it went into its bootloader after all, only late
        await bench.Shows(UpdateTexts.NoBootloader(Serial));
        bench.Box.HangsUp = _ => false; // the user has switched it off and on
        await bench.Shows(UpdateTexts.Runs(Serial, "FW0.1.0"));

        bench.Rig.Click(UpdateTexts.Update);
        Assert.Equal("", bench.Page.Result);
        Assert.NotEqual("", bench.Page.Question);
        Assert.Empty(bench.Flasher.Written);
    }

    [AvaloniaFact]
    public async Task Nothing_is_left_to_repeat_after_the_user_has_left_a_box_that_runs()
    {
        await using var bench = new Bench();
        bench.Box.HangsUp = _ => false;
        bench.Flasher.Waiting = () => [Other];
        await bench.Start();
        await bench.Shows(UpdateTexts.Runs(Serial, "FW0.1.0"));
        await bench.Rig.Link.Disconnect();
        Assert.Equal("", bench.Page.Result);
        Assert.False(bench.Page.CanTryAgain);
        Assert.True(bench.Page.ChooseFileCommand.CanExecute(null));
    }

    [AvaloniaFact]
    public async Task A_problem_with_the_computer_while_the_box_waits_can_be_repeated()
    {
        await using var bench = new Bench();
        Func<string, IProgress<int>, Task<bool>> write = bench.Flasher.Write;
        bench.Flasher.Write = (_, _) => throw new FlasherException(UpdateTexts.NoTemporaryFile);
        await bench.Start();
        Assert.Equal(UpdateTexts.NoTemporaryFile + " " + UpdateTexts.AfterThat(Serial), await bench.Result());
        bench.Flasher.Write = write;
        bench.Rig.Click(UpdateTexts.TryAgain);
        Assert.Equal(UpdateTexts.Done("FW0.1.0", "FW0.2.0"), await bench.Result());
    }

    [AvaloniaFact]
    public async Task A_box_that_comes_back_late_still_gets_its_result()
    {
        await using var bench = new Bench(timing: Quick with { Back = TimeSpan.FromMilliseconds(100) });
        bench.Flasher.Write = (_, _) => Task.FromResult(true);
        await bench.Start();
        Assert.Equal(UpdateTexts.NotBack(Serial), await bench.Result());
        bench.IsBack = true;
        await bench.Shows(UpdateTexts.Done("FW0.1.0", "FW0.1.0"));
        Assert.False(bench.Page.IsResultBad);
        Assert.Contains("same version", bench.Page.Result);
    }

    /// <summary>The first update on this computer: the driver is missing only once the bootloader is there.</summary>
    [AvaloniaFact]
    public async Task A_bootloader_that_cannot_be_used_is_said_with_the_solution_and_the_update_goes_on_after_it()
    {
        await using var bench = new Bench();
        Func<string[]> waiting = bench.Flasher.Waiting;
        (bench.Flasher.Waiting, bench.Flasher.Problem, bench.Flasher.Present) = (() => [Other], RecoveryTexts.NoDriver, [Other, Serial]);
        await bench.Start();
        await bench.Shows(RecoveryTexts.NoDriver + " " + UpdateTexts.AfterThat(Serial));
        Assert.Empty(bench.Flasher.Written);
        bench.Page.ShowWaiting([Serial]); // "Try again" is the way to go on, so there is no second one
        Assert.Empty(bench.Page.Offers);

        (bench.Flasher.Waiting, bench.Flasher.Problem) = (waiting, null);
        bench.Rig.Click(UpdateTexts.TryAgain);
        Assert.Equal(UpdateTexts.Done("FW0.1.0", "FW0.2.0"), await bench.Result());
        Assert.Equal([":31#"], bench.Changes);
    }

    /// <summary>The box did not go into its bootloader, and something else waits there without a driver.</summary>
    [AvaloniaFact]
    public async Task The_problem_of_another_device_is_not_said_to_be_that_of_the_box()
    {
        await using var bench = new Bench();
        (bench.Flasher.Waiting, bench.Flasher.Problem, bench.Flasher.Present) = (() => [], RecoveryTexts.NoDriver, [Other]);
        await bench.Start();
        await bench.Shows(UpdateTexts.NoBootloader(Serial) + " " + RecoveryTexts.AnotherDevice([RecoveryTexts.NoDriver]));
        Assert.Contains("not about the box", bench.Page.Result);
    }

    /// <summary>A written box may have started since then, whatever another device does.</summary>
    [AvaloniaFact]
    public async Task The_problem_of_another_device_does_not_keep_a_written_box_from_its_check()
    {
        await using var bench = new Bench(timing: Quick with { Back = TimeSpan.FromMilliseconds(100) });
        bench.Flasher.Write = (_, _) => Task.FromResult(true);
        await bench.Start();
        Assert.Equal(UpdateTexts.NotBack(Serial), await bench.Result());
        (bench.Flasher.Waiting, bench.Flasher.Problem, bench.Flasher.Present) = (() => [], RecoveryTexts.NoDriver, [Other]);
        bench.Rig.Click(UpdateTexts.TryAgain);
        Assert.Equal(UpdateTexts.NotBack(Serial), await bench.Result());
        Assert.Single(bench.Flasher.Written);
    }

    /// <summary>The question about another device was open when the box of the unfinished update got lost again.</summary>
    [AvaloniaFact]
    public async Task A_question_about_another_device_cannot_be_confirmed_while_an_update_waits_or_runs()
    {
        await using var bench = new Bench();
        bench.Flasher.Write = (_, _) => Task.FromResult(false);
        await bench.Start();
        Assert.Equal(UpdateTexts.NotWritten(Serial), await bench.Result());
        bench.IsBack = true;
        await bench.Shows(UpdateTexts.Runs(Serial, "FW0.1.0"));

        bench.Page.ShowWaiting([Other]);
        await Assert.Single(bench.Page.Offers).Finish.ExecuteAsync(null);
        (bench.Page.IsMine, bench.Page.IsDirect) = (true, true);
        Assert.True(bench.Page.ConfirmCommand.CanExecute(null));

        bench.IsBack = false;
        await bench.Shows(UpdateTexts.NotWritten(Serial));
        Assert.False(bench.Page.ConfirmCommand.CanExecute(null));
        Assert.Equal("", bench.Page.Question);

        var end = new TaskCompletionSource<bool>();
        bench.Flasher.Write = (_, _) => end.Task;
        bench.Rig.Click(UpdateTexts.TryAgain);
        await Rig.Until(() => bench.Flasher.Written.Count == 2, "the second write");
        (bench.Page.IsMine, bench.Page.IsDirect) = (true, true);
        Assert.False(bench.Page.ConfirmCommand.CanExecute(null));
        end.SetResult(false);
        await bench.Result();
        Assert.All(bench.Flasher.Written, w => Assert.Equal(Serial, w.Serial, ignoreCase: true));
    }

    /// <summary>The page hears a little later than the connection that the box is lost. "Try again" can already be used then.</summary>
    [AvaloniaFact]
    public async Task An_update_that_starts_closes_the_question_about_another_device()
    {
        await using var bench = new Bench();
        bench.Flasher.Write = (_, _) => Task.FromResult(false);
        await bench.Start();
        await bench.Result();
        bench.IsBack = true;
        await bench.Shows(UpdateTexts.Runs(Serial, "FW0.1.0"));
        bench.Page.ShowWaiting([Other]);
        await Assert.Single(bench.Page.Offers).Finish.ExecuteAsync(null);

        bench.IsBack = false;
        Assert.True(SpinWait.SpinUntil(() => bench.Page.CanTryAgain, Protocol.Tests.Waiting.LimitMs)); // blocks the thread of the page, so that it hears nothing
        Assert.NotEqual("", bench.Page.Question);
        Task run = bench.Page.TryAgainCommand.ExecuteAsync(null);
        Assert.Equal("", bench.Page.Question);
        await run;
    }

    [AvaloniaFact]
    public async Task A_bootloader_that_another_program_has_does_not_stop_the_update_of_this_box()
    {
        await using var bench = new Bench();
        bench.Flasher.Problem = RecoveryTexts.InUse;
        await bench.Start();
        Assert.Equal(UpdateTexts.Done("FW0.1.0", "FW0.2.0"), await bench.Result());
    }

    /// <summary>The look on USB goes on during the update, and sees its bootloader before, while and just after it is written.</summary>
    [AvaloniaTheory]
    [InlineData(true)]
    [InlineData(false)]
    public async Task No_notice_about_a_waiting_device_comes_during_an_update(bool isWritten)
    {
        await using var bench = new Bench();
        await bench.Ask();
        var shown = new List<string>();
        bench.Rig.Shell.PropertyChanged += (_, e) =>
        {
            if (e.PropertyName == nameof(ShellViewModel.Notice) && bench.Rig.Shell.Notice != "") shown.Add(bench.Rig.Shell.Notice);
        };
        bench.Page.Offers.CollectionChanged += (_, _) => shown.Add("an offer");
        int looks = 0;
        void Look()
        {
            bench.Page.ShowWaiting(bench.IsInBootloader ? [Serial] : []);
            if (bench.IsInBootloader) looks++;
        }

        bench.Page.PropertyChanged += (_, _) => Look();
        Func<string, IProgress<int>, Task<bool>> write = bench.Flasher.Write;
        bench.Flasher.Write = async (serial, progress) =>
        {
            for (int i = 0; i < 5; i++)
            {
                Look();
                await Task.Delay(1);
            }

            return isWritten && await write(serial, progress);
        };
        bench.Page.IsDirect = true;
        bench.Rig.Click(UpdateTexts.UpdateNow);
        Assert.Equal(isWritten ? UpdateTexts.Done("FW0.1.0", "FW0.2.0") : UpdateTexts.NotWritten(Serial), await bench.Result());
        Look();
        Assert.True(looks > 5);
        Assert.Empty(shown);
    }

    [AvaloniaFact]
    public async Task While_another_window_of_the_app_writes_no_update_starts()
    {
        await using var bench = new Bench();
        bench.Flasher.IsReservedElsewhere = true;
        await bench.Start();
        Assert.Equal(RecoveryTexts.OtherWindow, await bench.Result());
        Assert.Empty(bench.Changes);
        Assert.False(bench.Page.CanTryAgain);
    }

    [AvaloniaFact]
    public async Task Trying_again_while_another_window_of_the_app_writes_can_be_repeated()
    {
        await using var bench = new Bench();
        Func<string, IProgress<int>, Task<bool>> write = bench.Flasher.Write;
        bench.Flasher.Write = (_, _) => Task.FromResult(false);
        await bench.Start();
        await bench.Result();
        bench.Flasher.IsReservedElsewhere = true;
        bench.Rig.Click(UpdateTexts.TryAgain);
        await bench.Shows(RecoveryTexts.OtherWindow + " " + UpdateTexts.AfterThat(Serial));

        bench.Flasher.IsReservedElsewhere = false;
        bench.Flasher.Write = write;
        bench.Rig.Click(UpdateTexts.TryAgain);
        Assert.Equal(UpdateTexts.Done("FW0.1.0", "FW0.2.0"), await bench.Result());
    }

    public enum Failure
    {
        SearchThrows,
        NotFound,
        WriteThrows,
        WriteFails,
        NotBack,
    }

    public static TheoryData<Failure, Failure> Pairs()
    {
        var pairs = new TheoryData<Failure, Failure>();
        foreach (Failure first in Enum.GetValues<Failure>())
        {
            foreach (Failure second in Enum.GetValues<Failure>()) pairs.Add(first, second);
        }

        return pairs;
    }

    /// <summary>What the page says after a failure depends on what the tries before have done to the box, and it must hold when the box comes back.</summary>
    [AvaloniaTheory]
    [MemberData(nameof(Pairs))]
    public async Task Every_failure_after_every_other_one_says_only_what_is_true(Failure first, Failure second)
    {
        await using var bench = new Bench(timing: Quick with { Back = TimeSpan.FromMilliseconds(100) });
        Func<string[]> waiting = bench.Flasher.Waiting;
        bool isBegun = false, isWritten = false, wasWritten = false;
        foreach (Failure failure in new[] { first, second })
        {
            bench.Flasher.Waiting = failure switch
            {
                Failure.SearchThrows => () => bench.IsInBootloader ? throw new FlasherException(UpdateTexts.NoDfuUtil) : [Other],
                Failure.NotFound => () => [Other],
                _ => waiting,
            };
            bench.Flasher.Write = failure == Failure.WriteThrows ? (_, _) => throw new FlasherException(UpdateTexts.NoTemporaryFile) : (_, _) => Task.FromResult(failure == Failure.NotBack);
            if (failure is Failure.WriteFails or Failure.NotBack) (isBegun, isWritten) = (true, failure == Failure.NotBack);
            wasWritten |= isWritten;

            if (bench.Changes.Length == 0) await bench.Start();
            else bench.Rig.Click(UpdateTexts.TryAgain);
            string then = isWritten ? UpdateTexts.NotBack(Serial) : UpdateTexts.AfterThat(Serial);
            await bench.Shows(failure switch
            {
                Failure.SearchThrows => UpdateTexts.NoDfuUtil + " " + then,
                Failure.WriteThrows => UpdateTexts.NoTemporaryFile + " " + then,
                Failure.WriteFails => UpdateTexts.NotWritten(Serial),
                _ => isWritten ? UpdateTexts.NotBack(Serial) : isBegun ? UpdateTexts.NoBootloaderAgain(Serial) : UpdateTexts.NoBootloader(Serial),
            });
        }

        if (wasWritten) bench.Box.Answers[":32#"] = "UPBOX,BASE1,FW0.2.0,1," + Serial + ",0";
        bench.IsBack = true;
        await bench.Shows(wasWritten ? UpdateTexts.Done("FW0.1.0", "FW0.2.0") : UpdateTexts.Runs(Serial, "FW0.1.0"));
        Assert.Equal(!wasWritten, bench.Page.IsResultBad);
        Assert.Equal(wasWritten, bench.Box.Received.Contains(":46#")); // the check
        Assert.Equal([":31#"], bench.Changes);
    }

    /// <summary>The start of the firmware can get lost, and then the box still waits in its bootloader.</summary>
    [AvaloniaTheory]
    [InlineData(false)]
    [InlineData(true)]
    public async Task A_box_that_does_not_come_back_can_be_written_once_more(bool isDisconnected)
    {
        await using var bench = new Bench(timing: Quick with { Back = TimeSpan.FromMilliseconds(100) });
        Func<string, IProgress<int>, Task<bool>> write = bench.Flasher.Write;
        bench.Flasher.Write = (_, _) => Task.FromResult(true);
        await bench.Start();
        await bench.Result();
        if (isDisconnected) await bench.Rig.Link.Disconnect();
        await Task.Delay(100); // the page goes on looking
        Assert.Equal(UpdateTexts.NotBack(Serial), await bench.Result());

        bench.Flasher.Write = write;
        bench.Rig.Click(UpdateTexts.TryAgain);
        await bench.Shows(UpdateTexts.Done("FW0.1.0", "FW0.2.0"));
        Assert.Equal(2, bench.Flasher.Written.Count);
    }

    [AvaloniaFact]
    public async Task A_written_box_that_has_left_its_bootloader_is_checked_and_not_written_again()
    {
        await using var bench = new Bench(timing: Quick with { Back = TimeSpan.FromMilliseconds(100) });
        bench.Flasher.Write = (_, _) => Task.FromResult(true);
        await bench.Start();
        await bench.Result();
        bench.Flasher.Waiting = () => [];
        bench.Rig.Click(UpdateTexts.TryAgain);
        Assert.Equal(UpdateTexts.NotBack(Serial), await bench.Result());
        bench.IsBack = true;
        await bench.Shows(UpdateTexts.Done("FW0.1.0", "FW0.1.0"));
        Assert.Single(bench.Flasher.Written);
    }

    /// <summary>The page hears late that the box has gone. Until then it must not show the old firmware as the one that runs.</summary>
    [AvaloniaFact]
    public async Task The_old_firmware_is_not_shown_as_running_while_the_new_one_is_written()
    {
        await using var bench = new Bench();
        var shown = new List<string>();
        await bench.Ask();
        bench.Page.PropertyChanged += (_, e) =>
        {
            if (e.PropertyName is nameof(UpdateViewModel.Step) or nameof(UpdateViewModel.BoxText) or nameof(UpdateViewModel.Result)) shown.Add(bench.Page.BoxText);
        };
        bench.Flasher.Write = (_, _) => Task.FromResult(false);
        bench.Page.IsDirect = true;
        bench.Rig.Click(UpdateTexts.UpdateNow);
        Assert.Equal(UpdateTexts.NotWritten(Serial), await bench.Result());
        Assert.All(shown, text => Assert.Equal(UpdateTexts.Updating(Serial, "FW0.1.0"), text));
        Assert.NotEmpty(shown);
    }

    [AvaloniaFact]
    public async Task What_the_app_knew_before_the_update_is_not_taken_for_the_new_firmware()
    {
        await using var bench = new Bench();
        bench.Box.HangsUp = _ => false;
        bench.Box.Swallows = _ => bench.IsInBootloader; // the start of the bootloader has no answer, and the loss is noticed late
        await bench.Start();
        Assert.Equal(UpdateTexts.Done("FW0.1.0", "FW0.2.0"), await bench.Result());
        Assert.Equal([":31#"], bench.Changes);
    }

    [AvaloniaFact]
    public async Task A_box_that_the_user_disconnects_meanwhile_is_not_called_updated()
    {
        await using var bench = new Bench();
        bench.Flasher.Write = async (_, _) =>
        {
            await bench.Rig.Link.Disconnect();
            return true;
        };
        await bench.Start();
        Assert.Equal(UpdateTexts.Left, await bench.Result());
        Assert.True(bench.Page.IsResultBad);
    }

    [AvaloniaFact]
    public async Task The_window_stays_open_while_firmware_is_written()
    {
        await using var bench = new Bench();
        var end = new TaskCompletionSource<bool>();
        bench.Flasher.Write = (_, progress) =>
        {
            progress.Report(40);
            return end.Task;
        };
        await bench.Start();
        await Rig.Until(() => bench.Page.Percent == 40, "the progress");
        Assert.Equal(40, bench.Named<ProgressBar>("Progress").Value);
        Assert.Equal(UpdateTexts.Updating(Serial, "FW0.1.0"), bench.Page.BoxText);
        bench.Rig.Window.Close();
        Assert.True(bench.Rig.Window.IsVisible);
        Assert.Equal(UpdateTexts.CannotClose, bench.Rig.Shell.Notice);

        end.SetResult(false);
        await bench.Result();
        bench.Rig.Window.Close();
        Assert.False(bench.Rig.Window.IsVisible);
    }

    [AvaloniaTheory]
    [InlineData(true)]
    [InlineData(false)]
    public async Task While_another_program_uses_the_box_no_update_starts(bool isNina)
    {
        using var box = new ScriptedBox();
        var driver = new FakeDriver(box.Address) { IsSetupOpen = !isNina };
        using FakeDriver.Device? nina = isNina ? driver.Connect() : null;
        await using var bench = new Bench(open: driver.Open);
        await bench.Ask();
        Assert.Equal((isNina ? Texts.DisconnectOthers : Texts.CloseSetup, ""), (bench.Page.Result, bench.Page.Question));
        Assert.DoesNotContain(":31#", box.Received);
    }

    [AvaloniaTheory]
    [InlineData("R,10,0,0")]
    [InlineData("R,20,6,1")]
    public async Task After_the_check_the_app_goes_back_to_the_driver(string reset)
    {
        FakeDriver? driver = null;
        BoxConnection? link = null;
        await using var bench = new Bench(open: target => driver!.Open(target), makeDriver: address => driver = new(address));
        link = bench.Rig.Link;
        bench.Box.Answers[":46#"] = reset;
        await bench.Start();
        await bench.Result();
        await Rig.Until(() => link.Snapshot is { IsConnected: true, Driver: not null } && driver!.Devices == 1, "the driver");
        Assert.Contains("FW0.2.0", bench.Page.Result);
        using FakeDriver.Device nina = driver!.Connect();
        Assert.Equal([":31#"], bench.Changes);
    }

    [AvaloniaFact]
    public async Task A_simulator_cannot_be_updated()
    {
        using var box = new ScriptedBox();
        await using var rig = new Rig(new(BoxTarget.Simulator(box.Address), "firmware"));
        await rig.UntilConnected();
        var page = (UpdateViewModel)rig.Shell.SelectedPage;
        Assert.Equal(UpdateTexts.NotASimulator, page.BoxText);
        rig.AskForFirmware = () => Task.FromResult<SourceFile?>(new("upbox.bin", () => Task.FromResult<Stream>(new MemoryStream(Image("BASE1")))));
        await page.ChooseFileCommand.ExecuteAsync(null);
        Assert.False(page.UpdateCommand.CanExecute(null));
    }

    [AvaloniaFact]
    public async Task A_file_that_cannot_be_read_says_so()
    {
        await using var bench = new Bench();
        bench.Rig.AskForFirmware = () => Task.FromResult<SourceFile?>(new("gone.bin", () => throw new IOException()));
        await bench.Page.ChooseFileCommand.ExecuteAsync(null);
        Assert.Equal((UpdateTexts.CannotRead, true), (bench.Page.FileText, bench.Page.IsFileBad));
        bench.Rig.AskForFirmware = () => throw new InvalidOperationException();
        await bench.Page.ChooseFileCommand.ExecuteAsync(null);
        Assert.Equal(UpdateTexts.NoDialog, bench.Page.FileText);
    }
}
