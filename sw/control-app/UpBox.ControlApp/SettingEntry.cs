// SPDX-License-Identifier: GPL-3.0-or-later

using System.Globalization;
using CommunityToolkit.Mvvm.ComponentModel;
using UpBox.Protocol;

namespace UpBox.ControlApp;

/// <summary>One value to choose from.</summary>
/// <param name="Value">As the box writes it.</param>
public sealed record Choice(string Value, string Name)
{
    public override string ToString() => Name;
}

/// <summary>
/// One setting on the page: the value in the box, what the user made of it, and what is wrong with that. Values go to
/// and from the box as text; a unit with decimals exists only on the screen.
/// </summary>
public sealed partial class SettingEntry : ObservableObject
{
    private readonly SettingInfo info;
    private readonly int decimals;
    private string? inBox;

    public SettingEntry(SettingInfo info)
    {
        this.info = info;
        SettingText? text = SettingTexts.Find(info.Key);
        Name = text?.Name ?? info.Key;
        Explanation = text?.Explanation ?? Texts.UnknownSetting;
        IsAdvanced = text is { Advanced: true };
        Order = SettingTexts.Order(info.Key);
        if (IsNumber)
        {
            decimals = text?.Decimals ?? 0;
            Choices = MakeChoices(text?.Choices);
        }

        Range = Texts.SettingRange(text?.Unit ?? "", Shown(info.Min), Shown(info.Max), IsText,
            Choices != null || info.Default == "" ? "" : Shown(info.Default), Choices != null);
    }

    public string Key => info.Key;

    public SettingScope Scope => info.Scope;

    /// <summary>The key itself if this app does not know the setting.</summary>
    public string Name { get; }

    public string Explanation { get; }

    public bool IsAdvanced { get; }

    public int Order { get; }

    /// <summary>Unit, limits and default, for the user.</summary>
    public string Range { get; }

    /// <summary>Null for a setting to type in.</summary>
    [ObservableProperty]
    public partial IReadOnlyList<Choice>? Choices { get; private set; }

    /// <summary>The value in the box, for the user.</summary>
    [ObservableProperty]
    public partial string InBox { get; private set; } = "";

    /// <summary>What is in the field.</summary>
    [ObservableProperty]
    public partial string Text { get; set; } = "";

    /// <summary>The field differs from the box.</summary>
    [ObservableProperty]
    public partial bool IsChanged { get; private set; }

    /// <summary><see cref="InBox"/> may have changed since it was read.</summary>
    [ObservableProperty]
    public partial bool IsOld { get; internal set; }

    /// <summary>Changed in the box by this app, but not saved in it yet.</summary>
    [ObservableProperty]
    [NotifyPropertyChangedFor(nameof(Mark))]
    public partial bool IsUnsaved { get; internal set; }

    /// <summary>What is wrong with the value in the field, from the app or from the box. Empty if nothing is.</summary>
    [ObservableProperty]
    public partial string Error { get; private set; } = "";

    public string Mark => IsUnsaved ? Texts.NotSaved : "";

    /// <summary>The value to send, as the box writes it. Null while the field holds nonsense.</summary>
    public string? Value { get; private set; }

    /// <summary>The same as <see cref="Text"/> for a setting with choices.</summary>
    public Choice? Chosen
    {
        get => Choices?.FirstOrDefault(c => c.Value == Value);
        set
        {
            if (value != null) Text = value.Value; // a list that goes away chooses nothing
        }
    }

    private bool IsNumber => info.Type is SettingType.Integer or SettingType.Switch;

    private bool IsText => info.Type == SettingType.Text;

    /// <summary>
    /// The box has this value now. What the user wants to change stays in the field. If the box had that already, the field
    /// follows the box, also if the user has written the value in another way.
    /// </summary>
    internal void Read(string value)
    {
        IsOld = false;
        if (inBox == value) return;
        bool keep = IsChanged;
        inBox = value;
        if (Choices != null && Choices.All(c => c.Value != value)) Choices = [.. Choices, new(value, value)];
        InBox = Choices?.First(c => c.Value == value).Name ?? Shown(value);
        if (keep) Check();
        else Undo();
    }

    private string InField(string value) => Choices != null ? value : Shown(value);

    /// <summary>Puts the value of the box into the field.</summary>
    internal void Undo()
    {
        Text = inBox == null ? "" : InField(inBox);
        Check();
    }

    internal void Refuse(string why) => Error = why;

    partial void OnTextChanged(string value) => Check();

    private void Check()
    {
        (Value, Error) = Understand(Text ?? "");
        IsChanged = inBox != null && Value != inBox;
        if (!IsChanged) Error = ""; // the box has it, so it is right
        OnPropertyChanged(nameof(Chosen));
    }

    private (string? Value, string Error) Understand(string text)
    {
        if (IsText)
        {
            bool fits = (info.Min == null || text.Length >= info.Min) && (info.Max == null || text.Length <= info.Max);
            return fits ? (text, "") : (null, Texts.WrongLength(info.Min, info.Max));
        }

        if (!IsNumber) return (text, ""); // only the box knows what it means

        // A comma is the decimal separator of many keyboards. A thousands separator is not understood.
        string plain = text.Trim().Replace(',', '.').Replace('\u2212', '-');
        if (!decimal.TryParse(plain, NumberStyles.AllowLeadingSign | NumberStyles.AllowDecimalPoint, CultureInfo.InvariantCulture, out decimal shown))
            return (null, Texts.NotANumber);
        if (Math.Abs(shown) > int.MaxValue) return (null, Texts.OutOfRange(Shown(info.Min), Shown(info.Max)));
        decimal number = shown * Scale;
        if (number != decimal.Truncate(number)) return (null, Texts.TooManyDecimals(decimals));
        if (number < info.Min || number > info.Max) return (null, Texts.OutOfRange(Shown(info.Min), Shown(info.Max)));
        return (decimal.Truncate(number).ToString("0", CultureInfo.InvariantCulture), "");
    }

    private decimal Scale => SettingTexts.Scale(decimals);

    private string Shown(int? value) => value is { } v ? Shown(v.ToString(CultureInfo.InvariantCulture)) : "";

    private string Shown(string value) => SettingTexts.WithDecimals(value, decimals);

    /// <summary>The named values within the limits of the box, and those that newer firmware has beyond them.</summary>
    private Choice[]? MakeChoices(string[]? names)
    {
        const int Most = 20; // more is a number to type in
        if (info is not { Min: { } min, Max: { } max } || max < min || (long)max - min >= Most) return null;
        if (names == null && info.Type != SettingType.Switch) return null;
        return [.. Enumerable.Range(min, max - min + 1).Select(n => (Value: n.ToString(CultureInfo.InvariantCulture), n))
            .Select(v => new Choice(v.Value, names != null && v.n >= 0 && v.n < names.Length ? names[v.n] : v.Value))];
    }
}
