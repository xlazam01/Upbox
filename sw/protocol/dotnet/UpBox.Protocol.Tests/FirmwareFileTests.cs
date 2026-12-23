// SPDX-License-Identifier: MIT

using System.Text;

namespace UpBox.Protocol.Tests;

/// <summary>
/// A test on the firmware files that PlatformIO built. Skipped unless UPBOX_FIRMWARE holds the path of its build folder
/// (fw/.pio/build). A folder without the files fails the test.
/// </summary>
public sealed class FirmwareTheoryAttribute : TheoryAttribute
{
    public FirmwareTheoryAttribute()
    {
        if (string.IsNullOrEmpty(FirmwareFileTests.BuildFolder)) Skip = "UPBOX_FIRMWARE is not set to the build folder of the firmware";
    }
}

public class FirmwareFileTests
{
    private const string Cut = "The firmware file is not complete. Download it again.";
    private const string Foreign = "This is not a firmware file for an UpBox.";
    private const int StartUp = 0x400, Values = 0xF00, Size = 0x1000;

    public static string? BuildFolder { get; } = Environment.GetEnvironmentVariable("UPBOX_FIRMWARE");

    private static byte[] Built(string target) => File.ReadAllBytes(Path.Combine(BuildFolder!, target, "firmware.bin"));

    private static void Put(byte[] file, int at, uint word) => BitConverter.GetBytes(word).CopyTo(file, at);

    /// <summary>A small file laid out like the real ones. The initial values of the variables are its last 256 bytes.</summary>
    private static byte[] Image(string marker = "UPBOX-IMG:BASE1;", uint stack = 0x20024000, uint reset = 0x08000001 + StartUp, int size = Size)
    {
        var file = new byte[size];
        Put(file, 0, stack);
        Put(file, 4, reset);
        Put(file, StartUp + 56, 0x20024000);
        Put(file, StartUp + 60, 0x20000000);
        Put(file, StartUp + 64, 0x20000000 + Size - Values);
        Put(file, StartUp + 68, 0x08000000 + Values);
        Encoding.ASCII.GetBytes(marker).CopyTo(file, 0x800);
        return file;
    }

    private static string? Problem(byte[] file, string? boxModel = "BASE1") => FirmwareFile.Check(file, boxModel).Problem;

    // If this fails after a change in fw/, programs already installed refuse the new firmware too: see FirmwareFile.End.
    [FirmwareTheory]
    [InlineData("g0b1")]
    [InlineData("g0b0")]
    public void The_built_firmware_fits(string target)
    {
        FirmwareCheck check = FirmwareFile.Check(Built(target), "BASE1");

        Assert.Null(check.Problem);
        Assert.True(check.Fits);
        Assert.Equal("BASE1", check.Model);
    }

    [FirmwareTheory]
    [InlineData("g0b1")]
    [InlineData("g0b0")]
    public void The_built_firmware_is_refused_when_cut_anywhere(string target)
    {
        byte[] file = Built(target);
        for (int size = 0; size < file.Length; size++)
        {
            byte[] part = file;
            Array.Resize(ref part, size);
            Assert.False(FirmwareFile.Check(part, "BASE1").Fits, "accepted after " + size + " of " + file.Length + " bytes");
        }

        byte[] last = file;
        Array.Resize(ref last, file.Length - 1);
        Assert.Equal(Cut, Problem(last));
    }

    [FirmwareTheory]
    [InlineData("g0b1")]
    [InlineData("g0b0")]
    public void The_built_firmware_is_refused_for_another_model_and_without_its_marker(string target)
    {
        byte[] file = Built(target);
        Assert.Equal("This firmware is for the model BASE1, but the box is a BASE2.", Problem(file, "BASE2"));

        // Latin-1: one character for each byte
        int marker = Encoding.GetEncoding(28591).GetString(file).IndexOf("UPBOX-IMG:", StringComparison.Ordinal);
        file[marker] = (byte)'X';
        Assert.Equal(Foreign, Problem(file));
    }

    [Fact]
    public void A_good_file_fits_and_names_its_model()
    {
        Assert.Equal(new FirmwareCheck(null, "BASE1"), FirmwareFile.Check(Image(), "BASE1"));
    }

    [Fact]
    public void A_box_in_its_bootloader_leaves_the_model_to_the_file()
    {
        Assert.Equal(new FirmwareCheck(null, "BASE2"), FirmwareFile.Check(Image("UPBOX-IMG:BASE2;"), null));
    }

    [Theory]
    [InlineData("BASE2")]
    [InlineData("base1")]
    [InlineData("BASE")]
    [InlineData("BASE10")]
    public void Another_model_is_refused(string model)
    {
        FirmwareCheck check = FirmwareFile.Check(Image("UPBOX-IMG:" + model + ";"), "BASE1");
        Assert.Equal("This firmware is for the model " + model + ", but the box is a BASE1.", check.Problem);
        Assert.Equal(model, check.Model);
    }

    [Theory]
    [InlineData("")]
    [InlineData("UPBOX-IMG:;")]
    [InlineData("UPBOX-IMG:BASE1")]
    [InlineData("UPBOX-IMG:BA SE1;")]
    [InlineData("ASTROUNIBOARD-IMG:REV2;")]
    public void A_file_without_a_whole_marker_is_refused(string marker) => Assert.Equal(Foreign, Problem(Image(marker)));

    [Fact]
    public void The_marker_is_found_after_a_broken_one() => Assert.Null(Problem(Image("UUPBOX-IMG:%s UPBOX-IMG:BASE1;")));

    [Theory]
    [InlineData(0x20000000u)] // no room for a stack
    [InlineData(0x20024008u)] // after the RAM
    [InlineData(0x20023FFCu)] // not on 8 bytes
    [InlineData(0xFFFFFFFFu)] // erased flash
    public void An_impossible_stack_pointer_is_refused(uint stack) => Assert.Equal(Foreign, Problem(Image(stack: stack)));

    [Theory]
    [InlineData(0x08000400u)] // not Thumb code
    [InlineData(0x08000001u)] // in the vector table
    [InlineData(0x08040001u)] // after the flash
    [InlineData(0x1FFF0001u)] // the bootloader
    [InlineData(0xFFFFFFFFu)]
    public void An_impossible_reset_vector_is_refused(uint reset) => Assert.Equal(Foreign, Problem(Image(reset: reset)));

    [Fact]
    public void A_start_after_the_end_of_the_file_means_a_cut_file() => Assert.Equal(Cut, Problem(Image(reset: 0x08002001)));

    [Fact]
    public void The_size_is_checked()
    {
        Assert.Equal("The firmware file is empty. Download it again.", Problem([]));
        Assert.Equal(Foreign, Problem(new byte[7]));
        Assert.Null(Problem(Image(size: FirmwareFile.MaxSize)));
        Assert.Equal("The file is too big for an UpBox: firmware has at most 256 KB.", Problem(Image(size: FirmwareFile.MaxSize + 1)));
    }

    [Fact]
    public void Other_files_are_refused()
    {
        Assert.Equal(Foreign, Problem(Encoding.ASCII.GetBytes(":020000040800F2\r\n:10000000004002200000000000000000000000008E\r\n UPBOX-IMG:BASE1;"))); // Intel HEX
        Assert.Equal(Foreign, Problem([0x7F, (byte)'E', (byte)'L', (byte)'F', 1, 1, 1, 0, .. new byte[500]]));
        Assert.Equal(Foreign, Problem([(byte)'P', (byte)'K', 3, 4, .. new byte[500]]));
        Assert.Equal(Foreign, Problem(new byte[Size]));
    }

    [Fact]
    public void A_file_that_does_not_show_its_end_is_refused()
    {
        byte[] file = Image();
        Put(file, StartUp + 68, 0);
        Assert.Equal("This program cannot tell whether the firmware file is complete. Update the program.", Problem(file));
    }
}
