// SPDX-License-Identifier: GPL-3.0-or-later

using Avalonia;
using Avalonia.Controls;
using Avalonia.Input;

namespace UpBox.ControlApp;

/// <summary>
/// A button for a page on which a text can come at any time and move what is below it. A usual button loses the click,
/// without a word, if it moves between press and release. This one also takes a release where it was when it was pressed.
/// </summary>
public class SteadyButton : Button
{
    private Rect pressedAt; // in the window
    private bool isClicked;

    protected override Type StyleKeyOverride => typeof(Button);

    protected override void OnPointerPressed(PointerPressedEventArgs e)
    {
        base.OnPointerPressed(e);
        pressedAt = TopLevel.GetTopLevel(this) is { } window && this.TranslatePoint(default, window) is { } corner ? new(corner, Bounds.Size) : default;
    }

    protected override void OnPointerReleased(PointerReleasedEventArgs e)
    {
        bool wasPressed = IsPressed && e.InitialPressMouseButton == MouseButton.Left; // not if it was hidden meanwhile
        isClicked = false;
        base.OnPointerReleased(e);
        if (wasPressed && !isClicked && IsEffectivelyVisible && pressedAt.Contains(e.GetPosition(TopLevel.GetTopLevel(this)))) OnClick();
    }

    protected override void OnClick()
    {
        isClicked = true;
        base.OnClick(); // does nothing if the button is disabled by now
    }
}
