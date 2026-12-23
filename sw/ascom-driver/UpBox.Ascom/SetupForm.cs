// SPDX-License-Identifier: GPL-3.0-or-later

using System.ComponentModel;
using System.Diagnostics;
using System.Drawing;
using System.Windows.Forms;
using ASCOM;
using UpBox.Protocol;

namespace UpBox.Ascom;

/// <summary>The window of the setup dialog. What it shows and does is in <see cref="Setup"/>.</summary>
internal sealed class SetupForm : Form
{
    private readonly Setup setup;
    private readonly ComboBox boxes = new() { DropDownStyle = ComboBoxStyle.DropDownList, DisplayMember = nameof(BoxChoice.Text), Dock = DockStyle.Fill };
    private readonly Button use = NewButton("Use this box");
    private readonly Label fixedWhy = NewValue();
    private readonly Label connection = NewValue();
    private readonly Label state = NewValue();
    private readonly Label faults = NewValue();
    private readonly Label firmware = NewValue();
    private readonly TextBox log = new()
    {
        Multiline = true, ReadOnly = true, WordWrap = false, ScrollBars = ScrollBars.Both, Dock = DockStyle.Fill,
        BackColor = SystemColors.Window, Font = new Font(FontFamily.GenericMonospace, 8.5f),
    };

    private readonly System.Windows.Forms.Timer timer = new() { Interval = 300 };
    private IReadOnlyList<BoxChoice> choices = [];
    private string problem = "";
    private volatile bool programEnded;

    public SetupForm(Setup setup, string title)
    {
        this.setup = setup;
        Text = title;
        Font = SystemFonts.MessageBoxFont;
        AutoScaleDimensions = new SizeF(96, 96);
        AutoScaleMode = AutoScaleMode.Dpi;
        StartPosition = FormStartPosition.CenterScreen;
        MinimizeBox = false; // the program behind it waits
        ShowIcon = false;
        TopMost = true; // or it opens behind the program that waits for it
        ClientSize = new Size(680, 480);
        MinimumSize = new Size(520, 400);

        var table = new TableLayoutPanel { Dock = DockStyle.Fill, ColumnCount = 3, Padding = new Padding(9) };
        table.ColumnStyles.Add(new ColumnStyle(SizeType.AutoSize));
        table.ColumnStyles.Add(new ColumnStyle(SizeType.Percent, 100));
        table.ColumnStyles.Add(new ColumnStyle(SizeType.AutoSize));

        table.Controls.Add(NewLabel("UpBox"), 0, 0);
        table.Controls.Add(boxes, 1, 0);
        table.Controls.Add(use, 2, 0);
        AddRow(table, 1, "", fixedWhy);
        AddRow(table, 2, "Connection", connection);
        AddRow(table, 3, "State", state);
        AddRow(table, 4, "Faults", faults);
        AddRow(table, 5, "Firmware", firmware);
        AddRow(table, 6, "Log", log);
        for (int row = 0; row < 6; row++) table.RowStyles.Add(new RowStyle(SizeType.AutoSize));
        table.RowStyles.Add(new RowStyle(SizeType.Percent, 100));
        table.RowStyles.Add(new RowStyle(SizeType.AutoSize));

        Button controlApp = NewButton("Open Control App"), logFolder = NewButton("Open log folder"), close = NewButton("Close");
        var buttons = new FlowLayoutPanel { AutoSize = true, Dock = DockStyle.Fill, FlowDirection = FlowDirection.RightToLeft, Margin = Padding.Empty };
        buttons.Controls.AddRange([close, logFolder, controlApp]);
        table.Controls.Add(buttons, 0, 7);
        table.SetColumnSpan(buttons, 3);
        Controls.Add(table);

        CancelButton = close;
        close.Click += (_, _) => Close();
        use.Click += (_, _) => Try(UseSelected);
        controlApp.Click += (_, _) => Try(OpenControlApp);
        logFolder.Click += (_, _) => Try(() => Process.Start("explorer.exe", "\"" + Log.Folder + "\"")?.Dispose());
        boxes.SelectedIndexChanged += (_, _) => Guard(() => ShowChoice(setup.ChosenSerial, setup.WhyFixed));
        timer.Tick += (_, _) => Tick();
        Shown += (_, _) =>
        {
            Activate();
            ScrollLogToEnd(); // it cannot before the window is there
        };
        ShowNow();
        timer.Start();
    }

    /// <summary>Shows the dialog and returns after it was closed. The programs that use the box do not notice it.</summary>
    public static void ShowFor(string title, SharedBox box, string simulator)
    {
        // A window needs a thread of the kind STA, and the calls of the programs come on others.
        Exception? error = null;
        int program = ClientProcess.OfThisCall();
        var thread = new Thread(() =>
        {
            try { Run(title, box, simulator, program); }
            catch (Exception e) { error = e; } // it must not end the process that the other programs use
        }) { Name = "UpBox setup", IsBackground = true };
        thread.SetApartmentState(ApartmentState.STA);
        thread.Start();
        thread.Join();
        if (error == null) return;
        Log.Write("The setup dialog failed: " + error);
        throw new DriverException("The setup of the UpBox failed: " + error.Message, error);
    }

    private static void Run(string title, SharedBox box, string simulator, int program)
    {
        using var watcher = new BoxWatcher();
        watcher.Start();
        using var setup = new Setup(box, () => watcher.Current, simulator);
        using var form = new SetupForm(setup, title);

        // A program that crashed would otherwise leave the dialog, and with it the open port.
        using IDisposable? watch = program == 0 ? null : ClientProcess.WhenEnded(program, () => form.programEnded = true);
        form.ShowDialog();
    }

    protected override void Dispose(bool disposing)
    {
        if (disposing) timer.Dispose();
        base.Dispose(disposing);
    }

    internal void Tick() => Guard(ShowNow);

    private void ShowNow()
    {
        if (programEnded)
        {
            Close();
            return;
        }

        SetupState now = setup.Now;
        Set(connection, now.Connection);
        Set(state, now.State);
        Set(faults, now.Faults);
        Set(firmware, now.Firmware);
        faults.ForeColor = now.IsConnected && now.Faults != Setup.NoFaults ? Color.Firebrick : ForeColor;

        string chosen = setup.ChosenSerial;
        string? why = setup.WhyFixed;
        if (why != null || !boxes.DroppedDown) ShowChoices(chosen, why);
        ShowChoice(chosen, why);
        ShowLog();
    }

    private void ShowChoices(string chosen, string? whyFixed)
    {
        // What the user has selected stays, but a list that is locked shows the box in use.
        IReadOnlyList<BoxChoice> found = setup.Choices(chosen);
        string wanted = whyFixed == null && boxes.SelectedItem is BoxChoice current ? current.Serial : chosen;
        BoxChoice selected = found.FirstOrDefault(c => Setup.IsSame(c.Serial, wanted)) ?? found.First(c => Setup.IsSame(c.Serial, chosen));
        if (!found.SequenceEqual(choices))
        {
            choices = found;
            boxes.BeginUpdate();
            boxes.Items.Clear();
            boxes.Items.AddRange([.. found]);
            boxes.EndUpdate();
        }

        if (!selected.Equals(boxes.SelectedItem)) boxes.SelectedItem = selected;
    }

    private void ShowChoice(string chosen, string? whyFixed)
    {
        Set(fixedWhy, whyFixed ?? Setup.Rule(chosen));
        boxes.Enabled = whyFixed == null;
        use.Enabled = whyFixed == null && boxes.SelectedItem is BoxChoice choice && !Setup.IsSame(choice.Serial, chosen);
    }

    private void ShowLog()
    {
        string end = Log.ReadEnd(Log.FilePath);
        if (end == log.Text) return;
        log.Text = end;
        ScrollLogToEnd();
    }

    private void ScrollLogToEnd()
    {
        log.Select(log.TextLength, 0);
        log.ScrollToCaret();
    }

    private void UseSelected()
    {
        if (boxes.SelectedItem is not BoxChoice choice) return;
        UseWaitCursor = true;
        try
        {
            if (setup.Choose(choice.Serial) is { } why) Tell(why);
        }
        finally { UseWaitCursor = false; }

        ShowNow();
    }

    private void OpenControlApp()
    {
        if (setup.OpenControlApp(Path.GetDirectoryName(Application.ExecutablePath)!) is { } why) Tell(why);
        else Close(); // it would cover the app, and it holds the port
    }

    /// <summary>
    /// For what runs by itself. Without it Windows Forms would show a window whose button ends the driver for all programs.
    /// The problem is in the dialog until the next time that works, and in the log once.
    /// </summary>
    private void Guard(Action action)
    {
        try
        {
            action();
            problem = "";
        }
        catch (Exception e) when (e is not OutOfMemoryException)
        {
            if (e.Message != problem) Log.Write("Setup: " + e);
            problem = e.Message;
            Set(fixedWhy, "The driver has a problem: " + problem);
            use.Enabled = false;
        }
    }

    /// <summary>An error of a button is a message, not the end of the dialog.</summary>
    private void Try(Action action)
    {
        try { action(); }
        catch (Exception e) when (e is not OutOfMemoryException)
        {
            Log.Write("Setup: " + e);
            Tell(e.Message);
        }
    }

    private void Tell(string text) => MessageBox.Show(this, text, Text, MessageBoxButtons.OK, MessageBoxIcon.Warning);

    private static void Set(Label label, string text)
    {
        if (label.Text != text) label.Text = text; // no flicker
    }

    private static void AddRow(TableLayoutPanel table, int row, string name, Control value)
    {
        table.Controls.Add(NewLabel(name), 0, row);
        table.Controls.Add(value, 1, row);
        table.SetColumnSpan(value, 2);
    }

    private static Label NewLabel(string text) => new() { Text = text, AutoSize = true, Margin = new Padding(3, 6, 9, 6) };

    // A device on USB gives some of the texts, so "&" stays what it is. Anchored to both sides, a long text wraps.
    private static Label NewValue() => new() { AutoSize = true, UseMnemonic = false, Margin = new Padding(3, 6, 3, 6), Anchor = AnchorStyles.Left | AnchorStyles.Right };

    private static Button NewButton(string text) => new() { Text = text, AutoSize = true, Padding = new Padding(6, 1, 6, 1) };
}
