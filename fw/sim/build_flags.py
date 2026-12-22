# SPDX-License-Identifier: GPL-3.0-or-later
"""PlatformIO script for the simulator: on Windows link the sockets, and the C++ runtime into the program."""
import sys

Import("env")  # noqa: F821

if sys.platform == "win32":
    env.Append(LIBS=["ws2_32"], LINKFLAGS=["-static"])  # noqa: F821
