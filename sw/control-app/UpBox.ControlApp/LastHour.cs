// SPDX-License-Identifier: GPL-3.0-or-later

namespace UpBox.ControlApp;

/// <summary>What a row of <see cref="LastHour"/> tells besides its values.</summary>
public enum RowNote : byte
{
    None,

    /// <summary>No values from here to the next row: there was no connection.</summary>
    NotConnected,

    /// <summary>The first row after the box was identified again: it may have restarted.</summary>
    ConnectedAgain,

    /// <summary>No values from here to the next row: the app did not run, for example because the computer slept.</summary>
    NotRecorded,
}

/// <summary>
/// The values of the last hour, one row for each second. All memory is reserved here at once, and a row that is older
/// than an hour gives its place to a new one, so it cannot grow. Row 0 is the oldest. NaN is a value that is missing.
/// </summary>
public sealed class LastHour(int columns)
{
    public const int Seconds = 3600;

    /// <summary>Both ends of the hour have one.</summary>
    public const int MaxRows = Seconds + 1;

    /// <summary>A second can be left out when the PC is busy. After more than this the line has a gap.</summary>
    private const int LongestStep = 5;

    private readonly long[] times = new long[MaxRows]; // seconds since 1970
    private readonly float[] values = new float[MaxRows * columns];
    private readonly RowNote[] notes = new RowNote[MaxRows];
    private int first;

    public int Count { get; private set; }

    /// <summary>What is reserved, however many rows there are.</summary>
    public int Bytes => times.Length * sizeof(long) + values.Length * sizeof(float) + notes.Length * sizeof(RowNote);

    public DateTimeOffset TimeOf(int row) => DateTimeOffset.FromUnixTimeSeconds(times[At(row)]);

    public RowNote NoteOf(int row) => notes[At(row)];

    public float Get(int row, int column) => values[At(row) * columns + column];

    /// <summary>The row whose values are those of this time, or -1 if there is none, as in a gap.</summary>
    public int RowAt(DateTimeOffset time)
    {
        long second = time.ToUnixTimeSeconds();
        int low = 0, high = Count; // the first row after the time
        while (low < high)
        {
            int middle = (low + high) / 2;
            if (times[At(middle)] <= second) low = middle + 1;
            else high = middle;
        }

        return low > 0 && second - times[At(low - 1)] < LongestStep && notes[At(low - 1)] is RowNote.None or RowNote.ConnectedAgain ? low - 1 : -1;
    }

    /// <summary>False if this second has a row already; nothing is changed then.</summary>
    public bool Add(DateTimeOffset time, ReadOnlySpan<float> row, RowNote note = RowNote.None)
    {
        long second = time.ToUnixTimeSeconds();
        if (Count > 0)
        {
            long last = times[At(Count - 1)];
            if (second <= last && second > last - LongestStep) return false;
            if (second <= last) Shift(second - 1 - last); // the clock of the PC was set back
            else if (second - last > LongestStep && !IsBroken) Break(RowNote.NotRecorded);
        }

        Append(second, row, note);
        return true;
    }

    /// <summary>The lines end here. The next row starts them again.</summary>
    public void Break(RowNote note)
    {
        if (Count == 0 || IsBroken) return;
        Span<float> nothing = stackalloc float[columns];
        nothing.Fill(float.NaN);
        Append(times[At(Count - 1)] + 1, nothing, note);
    }

    public void Clear() => (first, Count) = (0, 0);

    private bool IsBroken => notes[At(Count - 1)] is RowNote.NotConnected or RowNote.NotRecorded;

    private int At(int row) => (first + row) % MaxRows;

    private void Append(long second, ReadOnlySpan<float> row, RowNote note)
    {
        while (Count > 0 && times[first] < second - Seconds)
        {
            first = (first + 1) % MaxRows;
            Count--;
        }

        int at = At(Count++);
        (times[at], notes[at]) = (second, note);
        row.CopyTo(values.AsSpan(at * columns, columns));
    }

    private void Shift(long by)
    {
        for (int row = 0; row < Count; row++) times[At(row)] += by;
    }
}
