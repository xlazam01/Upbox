// SPDX-License-Identifier: GPL-3.0-or-later

using System.Runtime.CompilerServices;

namespace UpBox.Ascom.Tests
{
    /// <summary>
    /// The tests run at the same time in one process, and many block a pool thread while they wait. On a PC with one or
    /// two cores the pool starts with as many threads and adds only one or two a second, so others would time out.
    /// Measured: at most 16 are busy at once. 64 leaves room for more tests, and costs nothing while they are not used.
    /// The driver itself does not need it: alone in its process, six programs connect and switch with a single one.
    /// </summary>
    internal static class PoolThreads
    {
        [ModuleInitializer]
        internal static void Provide()
        {
            ThreadPool.GetMinThreads(out int workers, out int ports);
            ThreadPool.SetMinThreads(Math.Max(workers, 64), ports);
        }
    }
}

namespace System.Runtime.CompilerServices
{
    /// <summary>The compiler needs it, and .NET Framework does not have it.</summary>
    [AttributeUsage(AttributeTargets.Method)]
    internal sealed class ModuleInitializerAttribute : Attribute;
}
