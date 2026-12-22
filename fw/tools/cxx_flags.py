# SPDX-License-Identifier: GPL-3.0-or-later
"""PlatformIO script for the target builds: C++ flags for every library, and the RAM limit as an error."""
import subprocess
import sys

Import("env")  # noqa: F821

# C++ only (ADR 0001); C sources would warn about them.
env.Append(CXXFLAGS=["-fno-exceptions", "-fno-rtti", "-fno-threadsafe-statics"])  # noqa: F821


def check_ram(target, source, env):
    """PlatformIO stops on too much flash, but only warns about RAM (FW-63)."""
    limit = int(env.BoardConfig().get("upload.maximum_ram_size"))
    out = subprocess.run([env.subst("$SIZETOOL"), str(target[0])], capture_output=True, text=True, check=True,
                         env=env["ENV"]).stdout
    _, data, bss = (int(n) for n in out.splitlines()[1].split()[:3])
    if data + bss > limit:
        sys.stderr.write(f"Error: static RAM {data + bss} bytes is over the limit of {limit} bytes\n")
        return 1
    return 0


env.AddPostAction("$BUILD_DIR/${PROGNAME}.elf", check_ram)  # noqa: F821
