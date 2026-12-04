using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Runtime.InteropServices;
using System.Text;

namespace Gpw.Client
{
    internal sealed class HardwareSnapshot
    {
        public int sequence;
        public string sampledUtc = "";
        public double? cpuPercent, memoryPercent, gpuTemperature, diskPercent;
        public string diskLabel = "", gpuName = "", gpuSource = "", error = "";
    }

    internal sealed class HardwareMonitor : IDisposable
    {
        [StructLayout(LayoutKind.Sequential)]
        private struct FileTime { public uint Low, High; public ulong Value { get { return ((ulong)High << 32) | Low; } } }
        [StructLayout(LayoutKind.Sequential)]
        private struct MemoryStatus
        {
            public uint Length, Load;
            public ulong TotalPhysical, AvailablePhysical, TotalPage, AvailablePage, TotalVirtual, AvailableVirtual, AvailableExtended;
        }
        [DllImport("kernel32.dll", SetLastError = true)]
        [return: MarshalAs(UnmanagedType.Bool)]
        private static extern bool GetSystemTimes(out FileTime idle, out FileTime kernel, out FileTime user);
        [DllImport("kernel32.dll", SetLastError = true)]
        [return: MarshalAs(UnmanagedType.Bool)]
        private static extern bool GlobalMemoryStatusEx(ref MemoryStatus memory);
        [DllImport("kernel32.dll", CharSet = CharSet.Unicode, SetLastError = true)]
        private static extern IntPtr LoadLibraryEx(string path, IntPtr file, uint flags);
        [DllImport("kernel32.dll", CharSet = CharSet.Ansi, ExactSpelling = true, SetLastError = true)]
        private static extern IntPtr GetProcAddress(IntPtr module, string name);
        [DllImport("kernel32.dll", SetLastError = true)]
        [return: MarshalAs(UnmanagedType.Bool)]
        private static extern bool FreeLibrary(IntPtr module);

        [UnmanagedFunctionPointer(CallingConvention.Cdecl)] private delegate int NvmlInit();
        [UnmanagedFunctionPointer(CallingConvention.Cdecl)] private delegate int NvmlShutdown();
        [UnmanagedFunctionPointer(CallingConvention.Cdecl)] private delegate int NvmlCount(out uint count);
        [UnmanagedFunctionPointer(CallingConvention.Cdecl)] private delegate int NvmlHandle(uint index, out IntPtr device);
        [UnmanagedFunctionPointer(CallingConvention.Cdecl)] private delegate int NvmlTemperature(IntPtr device, uint sensor, out uint temperature);
        [UnmanagedFunctionPointer(CallingConvention.Cdecl, CharSet = CharSet.Ansi)] private delegate int NvmlName(IntPtr device, StringBuilder name, uint length);

        private readonly object gate = new object();
        private int sequence;
        private bool disposed, haveCpu, triedGpu, gpuInitialized;
        private ulong previousIdle, previousKernel, previousUser;
        private IntPtr gpuModule, gpuDevice;
        private NvmlShutdown shutdownGpu;
        private NvmlTemperature readGpuTemperature;
        private string gpuName = "", gpuError = "";
        private AmdGpuTemperature amdGpu;

        internal HardwareSnapshot Sample(string clientPath)
        {
            // Disposal may arrive while the window's asynchronous sample is still finishing.
            lock (gate)
            {
                HardwareSnapshot sample = new HardwareSnapshot {
                    sequence = ++sequence,
                    sampledUtc = DateTime.UtcNow.ToString("o", CultureInfo.InvariantCulture)
                };
                if (disposed) { sample.error = "硬件采样已结束"; return sample; }
                List<string> errors = new List<string>();
                try { SampleCpu(sample, errors); }
                catch (Exception ex) { errors.Add("CPU 采样不可用（" + ex.GetType().Name + "）"); }
                try { SampleMemory(sample, errors); }
                catch (Exception ex) { errors.Add("内存采样不可用（" + ex.GetType().Name + "）"); }
                try { SampleDisk(sample, clientPath); }
                catch (Exception ex) { errors.Add("磁盘空间不可用（" + ex.GetType().Name + "）"); }
                try { SampleGpu(sample, errors); }
                catch (Exception ex) { errors.Add("GPU 温度不可用（" + ex.GetType().Name + "）"); }
                sample.error = String.Join("；", errors.ToArray());
                return sample;
            }
        }

        private void SampleCpu(HardwareSnapshot sample, List<string> errors)
        {
            FileTime idle, kernel, user;
            if (!GetSystemTimes(out idle, out kernel, out user))
            {
                errors.Add("CPU 采样不可用（Win32 " + Marshal.GetLastWin32Error() + "）"); return;
            }
            ulong nextIdle = idle.Value, nextKernel = kernel.Value, nextUser = user.Value;
            if (haveCpu && nextIdle >= previousIdle && nextKernel >= previousKernel && nextUser >= previousUser)
            {
                ulong total = (nextKernel - previousKernel) + (nextUser - previousUser);
                ulong idleDelta = nextIdle - previousIdle;
                // Windows kernel time includes idle time; only the non-idle delta is busy.
                if (total > 0 && idleDelta <= total) sample.cpuPercent = 100.0 * (total - idleDelta) / total;
            }
            previousIdle = nextIdle; previousKernel = nextKernel; previousUser = nextUser; haveCpu = true;
        }

        private static void SampleMemory(HardwareSnapshot sample, List<string> errors)
        {
            MemoryStatus memory = new MemoryStatus { Length = (uint)Marshal.SizeOf(typeof(MemoryStatus)) };
            if (GlobalMemoryStatusEx(ref memory)) sample.memoryPercent = memory.Load;
            else errors.Add("内存采样不可用（Win32 " + Marshal.GetLastWin32Error() + "）");
        }

        private static string LocalDriveRoot(string path)
        {
            if (String.IsNullOrWhiteSpace(path) || path.Length < 3 || !Char.IsLetter(path[0]) || path[1] != ':' || (path[2] != '\\' && path[2] != '/')) return null;
            string root = Path.GetPathRoot(Path.GetFullPath(path));
            DriveType type = new DriveInfo(root).DriveType;
            return type == DriveType.Network || type == DriveType.NoRootDirectory || type == DriveType.Unknown ? null : root;
        }

        private static void SampleDisk(HardwareSnapshot sample, string clientPath)
        {
            string root = null;
            try { root = LocalDriveRoot(clientPath); }
            catch (ArgumentException) { }
            catch (NotSupportedException) { }
            catch (IOException) { }
            string selected = root ?? LocalDriveRoot(RuntimePaths.ProjectRoot);
            if (selected == null) throw new IOException("没有可读取的本地磁盘。");
            DriveInfo disk = new DriveInfo(selected);
            sample.diskLabel = disk.Name.TrimEnd('\\');
            if (!disk.IsReady) throw new IOException("磁盘尚未就绪。");
            long total = disk.TotalSize, free = disk.TotalFreeSpace;
            if (total <= 0 || free < 0 || free > total) throw new IOException("磁盘空间采样无效。");
            sample.diskPercent = 100.0 * (total - free) / total;
        }

        private Delegate GpuFunction(string name, Type type)
        {
            IntPtr address = GetProcAddress(gpuModule, name);
            if (address == IntPtr.Zero) throw new EntryPointNotFoundException(name);
            return Marshal.GetDelegateForFunctionPointer(address, type);
        }

        private bool PrepareGpu()
        {
            if (triedGpu) return gpuDevice != IntPtr.Zero;
            triedGpu = true;
            try
            {
                // Never search the launcher directory or PATH for driver libraries.
                string path = Path.Combine(Environment.SystemDirectory, "nvml.dll");
                if (!File.Exists(path)) { gpuError = "GPU 温度不可用：系统未提供 NVIDIA NVML"; return false; }
                gpuModule = LoadLibraryEx(path, IntPtr.Zero, 0x00000100 | 0x00000800);
                if (gpuModule == IntPtr.Zero) { gpuError = "GPU 温度不可用：NVML 无法载入"; return false; }
                NvmlInit initialize = (NvmlInit)GpuFunction("nvmlInit_v2", typeof(NvmlInit));
                shutdownGpu = (NvmlShutdown)GpuFunction("nvmlShutdown", typeof(NvmlShutdown));
                NvmlCount countDevices = (NvmlCount)GpuFunction("nvmlDeviceGetCount_v2", typeof(NvmlCount));
                NvmlHandle getDevice = (NvmlHandle)GpuFunction("nvmlDeviceGetHandleByIndex_v2", typeof(NvmlHandle));
                NvmlName readName = (NvmlName)GpuFunction("nvmlDeviceGetName", typeof(NvmlName));
                readGpuTemperature = (NvmlTemperature)GpuFunction("nvmlDeviceGetTemperature", typeof(NvmlTemperature));
                int status = initialize();
                if (status != 0) { gpuError = "GPU 温度不可用：NVML 初始化返回 " + status; ReleaseGpu(); return false; }
                gpuInitialized = true;
                uint count;
                status = countDevices(out count);
                if (status != 0 || count == 0) { gpuError = "GPU 温度不可用：未取得 NVIDIA 设备"; ReleaseGpu(); return false; }
                status = getDevice(0, out gpuDevice);
                if (status != 0 || gpuDevice == IntPtr.Zero) { gpuError = "GPU 温度不可用：设备读取返回 " + status; ReleaseGpu(); return false; }
                StringBuilder name = new StringBuilder(128);
                if (readName(gpuDevice, name, (uint)name.Capacity) == 0) gpuName = name.ToString().Trim();
                return true;
            }
            catch (Exception ex)
            {
                gpuError = "GPU 温度不可用（" + ex.GetType().Name + "）";
                ReleaseGpu(); return false;
            }
        }

        private void SampleGpu(HardwareSnapshot sample, List<string> errors)
        {
            if (!PrepareGpu())
            {
                if (amdGpu == null) amdGpu = new AmdGpuTemperature();
                if (!amdGpu.Read(sample))
                {
                    sample.gpuSource = gpuError + "; " + sample.gpuSource;
                    errors.Add("GPU 温度不可用：驱动未返回受支持的温度读数。");
                }
                return;
            }
            sample.gpuName = gpuName;
            uint temperature;
            int status = readGpuTemperature(gpuDevice, 0, out temperature);
            sample.gpuSource = "NVIDIA NVML=" + status;
            if (status == 0) sample.gpuTemperature = temperature;
            else errors.Add("GPU 温度不可用：NVML 返回 " + status);
        }

        // Read-only ADL2 declarations follow AMD's official display-library SDK.
        // https://github.com/GPUOpen-LibrariesAndSDKs/display-library/tree/master/include
        private sealed class AmdGpuTemperature : IDisposable
        {
            [StructLayout(LayoutKind.Sequential, CharSet = CharSet.Ansi)]
            private struct AdapterInfo
            {
                public int Size, Index;
                [MarshalAs(UnmanagedType.ByValTStr, SizeConst = 256)] public string Udid;
                public int Bus, Device, Function, Vendor;
                [MarshalAs(UnmanagedType.ByValTStr, SizeConst = 256)] public string Name;
                [MarshalAs(UnmanagedType.ByValTStr, SizeConst = 256)] public string Display;
                public int Present, Exist;
                [MarshalAs(UnmanagedType.ByValTStr, SizeConst = 256)] public string Driver;
                [MarshalAs(UnmanagedType.ByValTStr, SizeConst = 256)] public string DriverExt;
                [MarshalAs(UnmanagedType.ByValTStr, SizeConst = 256)] public string Pnp;
                public int OsDisplay;
            }
            [StructLayout(LayoutKind.Sequential)]
            private struct AdlTemperature { public int Size, MilliCelsius; }
            [UnmanagedFunctionPointer(CallingConvention.StdCall)] private delegate IntPtr Allocate(int bytes);
            [UnmanagedFunctionPointer(CallingConvention.Cdecl)] private delegate int Create(Allocate callback, int connectedOnly, out IntPtr context);
            [UnmanagedFunctionPointer(CallingConvention.Cdecl)] private delegate int Destroy(IntPtr context);
            [UnmanagedFunctionPointer(CallingConvention.Cdecl)] private delegate int Count(IntPtr context, out int count);
            [UnmanagedFunctionPointer(CallingConvention.Cdecl)] private delegate int Adapters(IntPtr context, IntPtr buffer, int bytes);
            [UnmanagedFunctionPointer(CallingConvention.Cdecl)] private delegate int TemperatureN(IntPtr context, int adapter, int sensor, out int value);
            [UnmanagedFunctionPointer(CallingConvention.Cdecl)] private delegate int Temperature6(IntPtr context, int adapter, out int value);
            [UnmanagedFunctionPointer(CallingConvention.Cdecl)] private delegate int Temperature5(IntPtr context, int adapter, int controller, ref AdlTemperature value);
            [UnmanagedFunctionPointer(CallingConvention.Cdecl)] private delegate int QueryPMLog(IntPtr context, int adapter, IntPtr output);

            private readonly List<IntPtr> allocations = new List<IntPtr>();
            private readonly List<AdapterInfo> adapters = new List<AdapterInfo>();
            private readonly Allocate allocate;
            private IntPtr module, context;
            private Destroy destroy;
            private TemperatureN temperatureN;
            private Temperature6 temperature6;
            private Temperature5 temperature5;
            private QueryPMLog queryPMLog;
            private bool tried;
            private string diagnostic = "";

            internal AmdGpuTemperature() { allocate = AllocateMemory; }
            private IntPtr AllocateMemory(int bytes)
            {
                if (bytes <= 0) return IntPtr.Zero;
                IntPtr pointer = IntPtr.Zero;
                try
                {
                    pointer = Marshal.AllocHGlobal(bytes);
                    lock (allocations) allocations.Add(pointer);
                    return pointer;
                }
                catch (Exception) { if (pointer != IntPtr.Zero) Marshal.FreeHGlobal(pointer); return IntPtr.Zero; }
            }
            private Delegate Function(string name, Type type, bool required)
            {
                IntPtr address = GetProcAddress(module, name);
                if (address == IntPtr.Zero)
                {
                    if (required) throw new EntryPointNotFoundException(name);
                    return null;
                }
                return Marshal.GetDelegateForFunctionPointer(address, type);
            }
            private bool Prepare()
            {
                if (tried) return context != IntPtr.Zero && adapters.Count != 0;
                tried = true;
                try
                {
                    string path = Path.Combine(Environment.SystemDirectory, IntPtr.Size == 8 ? "atiadlxx.dll" : "atiadlxy.dll");
                    if (!File.Exists(path)) { diagnostic = "AMD ADL2：系统驱动接口不存在"; return false; }
                    module = LoadLibraryEx(path, IntPtr.Zero, 0x00000100 | 0x00000800);
                    if (module == IntPtr.Zero) { diagnostic = "AMD ADL2：载入失败 Win32=" + Marshal.GetLastWin32Error(); return false; }
                    Create create = (Create)Function("ADL2_Main_Control_Create", typeof(Create), true);
                    destroy = (Destroy)Function("ADL2_Main_Control_Destroy", typeof(Destroy), true);
                    Count countAdapters = (Count)Function("ADL2_Adapter_NumberOfAdapters_Get", typeof(Count), true);
                    Adapters readAdapters = (Adapters)Function("ADL2_Adapter_AdapterInfo_Get", typeof(Adapters), true);
                    temperatureN = (TemperatureN)Function("ADL2_OverdriveN_Temperature_Get", typeof(TemperatureN), false);
                    temperature6 = (Temperature6)Function("ADL2_Overdrive6_Temperature_Get", typeof(Temperature6), false);
                    temperature5 = (Temperature5)Function("ADL2_Overdrive5_Temperature_Get", typeof(Temperature5), false);
                    queryPMLog = (QueryPMLog)Function("ADL2_New_QueryPMLogData_Get", typeof(QueryPMLog), false);
                    int status = create(allocate, 1, out context);
                    diagnostic = "AMD ADL2 Create=" + status;
                    if (status != 0 || context == IntPtr.Zero) { Dispose(); return false; }
                    int count;
                    status = countAdapters(context, out count);
                    diagnostic += "; Count=" + status + "(" + count + ")";
                    // ADL_MAX_ADAPTERS in the SDK is 250; this bounds the native buffer only.
                    if (status != 0 || count <= 0 || count > 250) { Dispose(); return false; }
                    int size = Marshal.SizeOf(typeof(AdapterInfo)), bytes = checked(size * count);
                    IntPtr buffer = Marshal.AllocHGlobal(bytes);
                    try
                    {
                        Marshal.Copy(new byte[bytes], 0, buffer, bytes);
                        for (int i = 0; i < count; i++) Marshal.WriteInt32(buffer, i * size, size);
                        status = readAdapters(context, buffer, bytes);
                        diagnostic += "; Adapters=" + status;
                        if (status != 0) { Dispose(); return false; }
                        for (int i = 0; i < count; i++)
                        {
                            AdapterInfo adapter = (AdapterInfo)Marshal.PtrToStructure(IntPtr.Add(buffer, i * size), typeof(AdapterInfo));
                            if ((adapter.Vendor == 1002 || adapter.Vendor == 0x1002) && adapter.Present != 0)
                                adapters.Add(adapter);
                        }
                    }
                    finally { Marshal.FreeHGlobal(buffer); }
                    adapters.Sort(delegate(AdapterInfo first, AdapterInfo second) {
                        bool firstDiscrete = (first.Name ?? "").IndexOf("Radeon RX", StringComparison.OrdinalIgnoreCase) >= 0;
                        bool secondDiscrete = (second.Name ?? "").IndexOf("Radeon RX", StringComparison.OrdinalIgnoreCase) >= 0;
                        return firstDiscrete == secondDiscrete ? first.Index.CompareTo(second.Index) : firstDiscrete ? -1 : 1;
                    });
                    if (adapters.Count == 0) { diagnostic += "; 无已连接 AMD 适配器"; Dispose(); return false; }
                    return true;
                }
                catch (Exception ex) { diagnostic += "; " + ex.GetType().Name; Dispose(); return false; }
            }

            internal bool Read(HardwareSnapshot sample)
            {
                if (!Prepare()) { sample.gpuSource = diagnostic; return false; }
                List<string> attempts = new List<string>();
                foreach (AdapterInfo adapter in adapters)
                {
                    if (sample.gpuName == "") sample.gpuName = (adapter.Name ?? "").Trim();
                    List<string> results = new List<string>();
                    int raw, status;
                    if (temperatureN != null)
                    {
                        status = temperatureN(context, adapter.Index, 1, out raw);
                        results.Add("ODN=" + status + "(raw=" + raw + ")");
                        // ODN's public contract omits the unit; keep its raw diagnostic only.
                    }
                    if (temperature6 != null)
                    {
                        status = temperature6(context, adapter.Index, out raw);
                        results.Add("OD6=" + status + "(mC=" + raw + ")");
                        if (status == 0) { SetReading(sample, adapter, raw / 1000.0, "OD6", results); return true; }
                    }
                    if (temperature5 != null)
                    {
                        AdlTemperature temperature = new AdlTemperature { Size = Marshal.SizeOf(typeof(AdlTemperature)) };
                        status = temperature5(context, adapter.Index, 0, ref temperature);
                        results.Add("OD5=" + status + "(mC=" + temperature.MilliCelsius + ")");
                        if (status == 0) { SetReading(sample, adapter, temperature.MilliCelsius / 1000.0, "OD5", results); return true; }
                    }
                    if (queryPMLog != null)
                    {
                        // Official ADLPMLogDataOutput: size + 256 {supported,value} pairs.
                        // ADL_PMLOG_TEMPERATURE_EDGE is sensor 8, with value directly in Celsius.
                        const int bytes = 4 + 256 * 8, edgeOffset = 4 + 8 * 8;
                        IntPtr output = Marshal.AllocHGlobal(bytes);
                        try
                        {
                            Marshal.Copy(new byte[bytes], 0, output, bytes); Marshal.WriteInt32(output, bytes);
                            status = queryPMLog(context, adapter.Index, output);
                            int supported = Marshal.ReadInt32(output, edgeOffset), value = Marshal.ReadInt32(output, edgeOffset + 4);
                            results.Add("PMLog=" + status + "(edgeSupported=" + supported + ", C=" + value + ")");
                            if (status == 0 && supported != 0) { SetReading(sample, adapter, value, "PMLog EDGE", results); return true; }
                        }
                        finally { Marshal.FreeHGlobal(output); }
                    }
                    attempts.Add("adapter=" + adapter.Index + ": " + String.Join(", ", results.ToArray()));
                }
                sample.gpuSource = diagnostic + "; " + String.Join("; ", attempts.ToArray());
                return false;
            }
            private void SetReading(HardwareSnapshot sample, AdapterInfo adapter, double celsius, string source, List<string> results)
            {
                sample.gpuName = (adapter.Name ?? "").Trim(); sample.gpuTemperature = celsius;
                sample.gpuSource = diagnostic + "; source=" + source + "; adapter=" + adapter.Index + "; " + String.Join(", ", results.ToArray());
            }
            public void Dispose()
            {
                if (context != IntPtr.Zero)
                {
                    try { if (destroy != null) destroy(context); }
                    catch (Exception) { }
                    context = IntPtr.Zero;
                }
                lock (allocations) { foreach (IntPtr pointer in allocations) Marshal.FreeHGlobal(pointer); allocations.Clear(); }
                adapters.Clear();
                if (module != IntPtr.Zero) { FreeLibrary(module); module = IntPtr.Zero; }
            }
        }

        private void ReleaseGpu()
        {
            if (gpuInitialized)
            {
                try { if (shutdownGpu != null) shutdownGpu(); }
                catch (Exception) { }
                gpuInitialized = false;
            }
            gpuDevice = IntPtr.Zero; readGpuTemperature = null; shutdownGpu = null;
            if (gpuModule != IntPtr.Zero) { FreeLibrary(gpuModule); gpuModule = IntPtr.Zero; }
        }

        public void Dispose()
        {
            lock (gate)
            {
                if (disposed) return;
                disposed = true;
                ReleaseGpu();
                if (amdGpu != null) amdGpu.Dispose();
            }
        }
    }
}
