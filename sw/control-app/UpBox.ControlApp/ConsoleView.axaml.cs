// SPDX-License-Identifier: GPL-3.0-or-later

using Avalonia.Controls;
using Avalonia.Input;
using Avalonia.Interactivity;
using Avalonia.Threading;

namespace UpBox.ControlApp;

public partial class ConsoleView : UserControl
{
    private const double NarrowBelow = 860;

    private bool following;

    public ConsoleView()
    {
        InitializeComponent();
        SizeChanged += (_, e) => Classes.Set("narrow", e.NewSize.Width < NarrowBelow);
        InputBox.AddHandler(KeyDownEvent, OnInputKey, RoutingStrategies.Tunnel); // before the field uses the arrows itself
        TrafficList.AddHandler(ScrollViewer.ScrollChangedEvent, OnScrolled);
        TrafficList.ItemsView.CollectionChanged += (_, _) => OnLinesChanged();
        TrafficList.TemplateApplied += (_, _) => OnLinesChanged(); // the page was opened
        QuestionPanel.PropertyChanged += (_, e) =>
        {
            if (e.Property != IsVisibleProperty) return;
            if (QuestionPanel.IsVisible) CancelButton.Focus(); // Enter must not send it by accident
            else Dispatcher.UIThread.Post(() => InputBox.Focus()); // it is enabled again only after this
        };
    }

    private void OnInputKey(object? sender, KeyEventArgs e)
    {
        if (DataContext is not ConsoleViewModel console) return;
        switch (e.Key)
        {
            case Key.Enter: console.SendCommand.Execute(null); break;
            case Key.Up: console.Older(); break;
            case Key.Down: console.Newer(); break;
            default: return;
        }

        InputBox.CaretIndex = InputBox.Text?.Length ?? 0;
        e.Handled = true;
    }

    /// <summary>A list that was at its end stays there when it gets lower, for example above a question.</summary>
    private static void OnScrolled(object? sender, ScrollChangedEventArgs e)
    {
        if (e.Source is not ScrollViewer list || e.ViewportDelta.Y == 0) return;
        double end = list.Offset.Y - e.OffsetDelta.Y + list.Viewport.Height - e.ViewportDelta.Y;
        if (end >= list.Extent.Height - e.ExtentDelta.Y - 2) list.ScrollToEnd();
    }

    /// <summary>
    /// The list stays at its end, unless the user has scrolled up to read. Asked when the lines change and not when the
    /// list scrolls, because the list also scrolls by itself when old lines go.
    /// </summary>
    private void OnLinesChanged()
    {
        if (following || TrafficList.Scroll is not { } before || before.Offset.Y + before.Viewport.Height < before.Extent.Height - 2) return;
        following = true;
        Dispatcher.UIThread.Post(() =>
        {
            following = false;
            TrafficList.UpdateLayout(); // the new lines have their place only after that
            if (TrafficList.Scroll is ScrollViewer list) list.ScrollToEnd();
        }, DispatcherPriority.Background);
    }
}
