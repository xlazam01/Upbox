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

    private static readonly UpdateTiming Quick = new(TimeSpan.FromMilliseconds(300), TimeSpan.FromSeconds(60), TimeSpan.FromMilliseconds(20));

    /// <summary>A box that disappears with <c>:31#</c> and comes back when <see cref="IsBack"/> is set.</summary>
    private sealed class Bench : IAsyncDisposable
    {
        public Bench(string? model = "BASE1", UpdateTiming? timing = null, Func<BoxTarget, IBoxSession>? open = null, Action<string>? makeDriver = null)
        {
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
            await ControlApp.Tests.Rig.Until(() => !Page.IsRunning && Page.Result != "", "the result", 30000);
            return Page.Result;
        }

        public async ValueTask DisposeAsync()
        {
            await Rig.DisposeAsync();
            Box.Dispose();
        }
    }

    /// <summary>Laid out like a real file. FirmwareFileTests has the details.</summary>
    private static byte[] Image(string? model)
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
        await using var bench = new Bench("BASE2");
        bench.Box.Silent = true;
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
        Assert.Equal(UpdateTexts.NoBootloader, await bench.Result());
        Assert.Empty(bench.Flasher.Written);

        bench.Flasher.Waiting = waiting;
        await Rig.Until(() => bench.Page.CanTryAgain, "a second try");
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
        Assert.Equal(UpdateTexts.NotWritten, await bench.Result());

        bench.Flasher.Write = write;
        await Rig.Until(() => bench.Page.CanTryAgain, "a second try");
        bench.Rig.Click(UpdateTexts.TryAgain);
        Assert.Equal(UpdateTexts.Done("FW0.1.0", "FW0.2.0"), await bench.Result());
        Assert.False(bench.Page.CanTryAgain);
    }

    [AvaloniaFact]
    public async Task A_box_that_comes_back_late_still_gets_its_result()
    {
        await using var bench = new Bench(timing: Quick with { Back = TimeSpan.FromMilliseconds(100) });
        bench.Flasher.Write = (_, _) => Task.FromResult(true);
        await bench.Start();
        Assert.Equal(UpdateTexts.NotBack, await bench.Result());
        bench.IsBack = true;
        await Rig.Until(() => bench.Page.Result == UpdateTexts.Done("FW0.1.0", "FW0.1.0"), "the result", 30000);
        Assert.False(bench.Page.IsResultBad);
        Assert.Contains("same version", bench.Page.Result);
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
        await Rig.Until(() => link.Snapshot is { IsConnected: true, Driver: not null } && driver!.Devices == 1, "the driver", 30000);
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
