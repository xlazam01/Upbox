// SPDX-License-Identifier: MIT

namespace UpBox.Protocol;

/// <summary>
/// The host protocol version this library speaks. Hosts refuse a box with a different
/// major version; within a major they ignore unknown keys.
/// </summary>
public static class ProtocolVersion
{
    public const int Major = 0;
    public const int Minor = 1;

    public static bool IsSupported(int boxMajor, int boxMinor) => boxMajor == Major;
}
