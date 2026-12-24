// SPDX-License-Identifier: GPL-3.0-or-later

using Avalonia.Controls;
using Avalonia.Threading;

namespace UpBox.ControlApp;

public partial class LogView : UserControl
{
    private bool following;

    public LogView()
    {
        InitializeComponent();
        LogList.AddHandler(ScrollViewer.ScrollChangedEvent, OnScrolled);
        LogList.ItemsView.CollectionChanged += (_, _) => OnLinesChanged();
        LogList.TemplateApplied += (_, _) => OnLinesChanged(); // the page was opened
    }

    /// <summary>A list that was at its end stays there when it gets lower, for example below the result of a report.</summary>
    private static void OnScrolled(object? sender, ScrollChangedEventArgs e)
    {
        if (e.Source is not ScrollViewer list || e.ViewportDelta.Y == 0) return;
        double end = list.Offset.Y - e.OffsetDelta.Y + list.Viewport.Height - e.ViewportDelta.Y;
        if (end >= list.Extent.Height - e.ExtentDelta.Y - 2) list.ScrollToEnd();
    }

    /// <summary>The list stays at its end, unless the user has scrolled up to read. As in <see cref="ConsoleView"/>.</summary>
    private void OnLinesChanged()
    {
        if (following || LogList.Scroll is not { } before || before.Offset.Y + before.Viewport.Height < before.Extent.Height - 2) return;
        following = true;
        Dispatcher.UIThread.Post(() =>
        {
            following = false;
            LogList.UpdateLayout(); // the new lines have their place only after that
            if (LogList.Scroll is ScrollViewer list) list.ScrollToEnd();
        }, DispatcherPriority.Background);
    }
}
