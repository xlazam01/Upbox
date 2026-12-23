// SPDX-License-Identifier: GPL-3.0-or-later

using CommunityToolkit.Mvvm.ComponentModel;

namespace UpBox.ControlApp;

/// <summary>
/// One page of the window. A new page is a class derived from this, an entry in <see cref="ShellViewModel.Pages"/> and
/// a data template in <c>MainWindow.axaml</c>.
/// </summary>
/// <param name="key">For <c>--page</c>.</param>
public abstract class Page(string key, string title) : ObservableObject
{
    public string Key { get; } = key;

    public string Title { get; } = title;

    /// <summary>The user goes to this page.</summary>
    public virtual void Opened()
    {
    }

    /// <summary>The user goes to another page.</summary>
    public virtual void Closed()
    {
    }
}
