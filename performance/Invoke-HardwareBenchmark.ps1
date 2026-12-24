<#
Synthetic benchmarks of this machine, independent of PowerFactory. This is a STRESS TEST: it loads processors
and memory. It runs only when no PowerFactory is open, and stops at once when one is started.

Two kinds of results, never to be mixed:
  independent  every thread solves its OWN problem: throughput of the machine
  shared       all threads solve ONE sparse system together (preconditioned CG): how one solve scales

  .\Invoke-HardwareBenchmark.ps1 -Label vm8
  .\Invoke-HardwareBenchmark.ps1 -Label vm8 -DiskTest        # also needs "allow_disk_test": true in policy.json

The limits (threads, memory, free disk, run time) come from policy.json next to this file and are watched while
every test runs. The kernels are C# compiled in memory (Add-Type); native Windows calls are compiled only for the
disk test. Keep this file pure ASCII: Windows PowerShell 5.1 reads a file without byte order mark as ANSI.
#>
[CmdletBinding()]
param(
    [ValidatePattern('^[A-Za-z0-9_-]{1,32}$')][string]$Label = 'bench',
    [string[]]$Threads = @('1', '2', '4', '8', '16', '32', '48'),   # also '1,2,4', as "powershell -File" passes it
    [ValidateRange(1, 60)][int]$Seconds = 3,
    [ValidateRange(1, 10)][int]$Repeats = 3,
    [ValidateRange(50, 1000)][int]$GridSide = 245,          # sparse system with GridSide^2 unknowns
    [ValidateRange(16, 2048)][int]$DiskMB = 512,
    [switch]$DiskTest,
    [string]$OutputFolder = '',          # must lie inside an approved folder of policy.json; empty: the first one
    [switch]$DefineOnly                  # only define the functions (used by the tests)
)
$ErrorActionPreference = 'Stop'
if ($ExecutionContext.SessionState.LanguageMode -ne 'FullLanguage') {
    Write-Error 'PowerShell runs in Constrained Language Mode (application control). The benchmark does not run like this; ask IT to approve it.' -ErrorAction Continue
    exit 2
}
$inv = [System.Globalization.CultureInfo]::InvariantCulture
$utf8 = New-Object System.Text.UTF8Encoding($false)
$onWindows = [Environment]::OSVersion.Platform -eq 'Win32NT'
$version = '3.0'

# Policy, path, access right and log functions are shared with the monitor.
$labelKept = $Label; $outputKept = $OutputFolder; $defineKept = [bool]$DefineOnly
. (Join-Path $PSScriptRoot 'Monitor-PowerFactory.ps1') -DefineOnly
$Label = $labelKept; $OutputFolder = $outputKept; $DefineOnly = $defineKept; $version = '3.0'; $logSource = 'benchmark'

$source = @'
using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Threading;

public static class PFBench3
{
    static volatile bool stop;
    static volatile bool go;
    static volatile string error;
    static List<Thread> threads = new List<Thread>();
    static double[] done;
    static double[] spent;
    public static double Sink;
    public static double[] Result;

    public static void Stop() { stop = true; }
    public static string Error { get { return error; } }
    public static bool Running { get { foreach (Thread t in threads) if (t.IsAlive) return true; return false; } }
    // True when every thread has ended within the time.
    public static bool Wait(int milliseconds)
    {
        Stopwatch w = Stopwatch.StartNew();
        foreach (Thread t in threads.ToArray()) if (!t.Join((int)Math.Max(1, milliseconds - w.ElapsedMilliseconds))) return false;
        return true;
    }

    static void Fail(Exception e) { error = e.GetType().Name; stop = true; }

    static Thread NewThread(ThreadStart body)
    {
        Thread t = new Thread(body);
        t.IsBackground = true;
        t.Priority = ThreadPriority.BelowNormal;
        return t;
    }

    static void Reset() { stop = false; go = false; error = null; Result = null; threads = new List<Thread>(); }

    // ---- independent: every thread has its own data and works until the time is over ----
    public static void Start(string kernel, int count, double seconds, int side)
    {
        Reset();
        done = new double[count]; spent = new double[count];
        CountdownEvent ready = new CountdownEvent(count);
        for (int i = 0; i < count; i++)
        {
            int index = i;
            threads.Add(NewThread(delegate()
            {
                try
                {
                    Func<double> unit = null;
                    try { if (!stop) { unit = Make(kernel, side); unit(); } } finally { ready.Signal(); }
                    while (!go && !stop) Thread.Sleep(1);
                    Stopwatch w = Stopwatch.StartNew();
                    double work = 0;
                    while (!stop && w.Elapsed.TotalSeconds < seconds) work += unit();
                    done[index] = work; spent[index] = w.Elapsed.TotalSeconds;
                }
                catch (Exception e) { Fail(e); }
            }));
        }
        threads.Add(NewThread(delegate() { ready.Wait(); go = true; }));
        foreach (Thread t in threads) t.Start();
    }

    public static double Rate()
    {
        double rate = 0;
        for (int i = 0; i < done.Length; i++) if (spent[i] > 0) rate += done[i] / spent[i];
        return rate;
    }

    class Matrix { public int n; public int[] rows; public int[] columns; public double[] values; }

    // Five point stencil of a side x side grid: symmetric, positive definite, about 5 entries per row.
    static Matrix Grid(int side)
    {
        Matrix m = new Matrix();
        m.n = side * side;
        m.rows = new int[m.n + 1];
        List<int> col = new List<int>(); List<double> val = new List<double>();
        for (int i = 0; i < m.n; i++)
        {
            int x = i % side, y = i / side;
            if (y > 0) { col.Add(i - side); val.Add(-1); }
            if (x > 0) { col.Add(i - 1); val.Add(-1); }
            col.Add(i); val.Add(4.01);
            if (x < side - 1) { col.Add(i + 1); val.Add(-1); }
            if (y < side - 1) { col.Add(i + side); val.Add(-1); }
            m.rows[i + 1] = col.Count;
        }
        m.columns = col.ToArray(); m.values = val.ToArray();
        return m;
    }

    static void Multiply(Matrix m, double[] p, double[] q, int from, int to)
    {
        for (int i = from; i < to; i++)
        {
            double s = 0;
            for (int e = m.rows[i]; e < m.rows[i + 1]; e++) s += m.values[e] * p[m.columns[e]];
            q[i] = s;
        }
    }

    // ---- shared: one system, fixed number of CG iterations, all threads together ----
    // Result: {seconds for all solves, solves, residual norm of the last solve}.
    public static void StartShared(int count, double seconds, int side, int iterations)
    {
        Reset();
        Thread coordinator = NewThread(delegate()
        {
            try { Result = Shared(count, seconds, side, iterations); } catch (Exception e) { Fail(e); }
        });
        threads.Add(coordinator);
        coordinator.Start();
    }

    static double[] Shared(int count, double seconds, int side, int iterations)
    {
        Matrix m = Grid(side);
        int n = m.n;
        double[] x = new double[n], r = new double[n], p = new double[n], q = new double[n], z = new double[n];
        const int Block = 1024;                     // reductions per block: same result for any thread count
        int blocks = (n + Block - 1) / Block;
        double[] partial = new double[blocks];
        double alpha = 0, beta = 0, rz = 0, residual = 0;
        int solves = 0, warm = 1;
        bool more = true, halt = false;
        Stopwatch watch = new Stopwatch();
        Barrier barrier = new Barrier(count);
        List<Thread> team = new List<Thread>();
        for (int w = 0; w < count; w++)
        {
            int index = w;
            int first = blocks * index / count, last = blocks * (index + 1) / count;
            int from = first * Block, to = Math.Min(n, last * Block);
            team.Add(NewThread(delegate()
            {
                try
                {
                    while (more && !halt)
                    {
                        for (int b = first; b < last; b++)
                        {
                            double s = 0;
                            for (int i = b * Block; i < Math.Min(n, (b + 1) * Block); i++)
                            {
                                x[i] = 0; r[i] = 1.0 + (i % 7) * 0.1; z[i] = r[i] / 4.01; p[i] = z[i];
                                s += r[i] * z[i];
                            }
                            partial[b] = s;
                        }
                        barrier.SignalAndWait();
                        if (index == 0) { rz = 0; for (int b = 0; b < blocks; b++) rz += partial[b]; halt = stop; }
                        barrier.SignalAndWait();
                        for (int step = 0; step < iterations && !halt; step++)
                        {
                            Multiply(m, p, q, from, to);
                            for (int b = first; b < last; b++)
                            {
                                double s = 0;
                                for (int i = b * Block; i < Math.Min(n, (b + 1) * Block); i++) s += p[i] * q[i];
                                partial[b] = s;
                            }
                            barrier.SignalAndWait();
                            if (index == 0) { double pq = 0; for (int b = 0; b < blocks; b++) pq += partial[b]; alpha = rz / pq; }
                            barrier.SignalAndWait();
                            for (int b = first; b < last; b++)
                            {
                                double s = 0;
                                for (int i = b * Block; i < Math.Min(n, (b + 1) * Block); i++)
                                {
                                    x[i] += alpha * p[i]; r[i] -= alpha * q[i]; z[i] = r[i] / 4.01; s += r[i] * z[i];
                                }
                                partial[b] = s;
                            }
                            barrier.SignalAndWait();
                            if (index == 0) { double next = 0; for (int b = 0; b < blocks; b++) next += partial[b]; beta = next / rz; rz = next; }
                            barrier.SignalAndWait();
                            for (int i = from; i < to; i++) p[i] = z[i] + beta * p[i];
                            if (index == 0) halt = stop;
                            barrier.SignalAndWait();
                        }
                        if (index == 0 && !halt)
                        {
                            double s = 0; for (int i = 0; i < n; i++) s += r[i] * r[i];
                            residual = Math.Sqrt(s);
                            if (warm > 0) { warm--; watch.Start(); }          // the first solve warms up the JIT
                            else solves++;
                            more = solves == 0 || watch.Elapsed.TotalSeconds < seconds;
                        }
                        barrier.SignalAndWait();
                    }
                }
                catch (Exception e) { Fail(e); halt = true; barrier.RemoveParticipant(); }
            }));
        }
        foreach (Thread t in team) t.Start();
        foreach (Thread t in team) t.Join();
        watch.Stop();
        return new double[] { watch.Elapsed.TotalSeconds, solves, residual };
    }

    // Returns a function doing one unit of work and returning its size (FLOP, or bytes for "triad").
    static Func<double> Make(string kernel, int side)
    {
        if (kernel == "float64")
        {
            return delegate()
            {
                double a = 1.0, b = 1.1, c = 1.2, d = 1.3, m = 0.999999, k = 1e-6;
                for (int i = 0; i < 1000000; i++) { a = a * m + k; b = b * m + k; c = c * m + k; d = d * m + k; }
                Sink = a + b + c + d;
                return 8e6;
            };
        }
        if (kernel == "matmul")
        {
            int n = 160;
            double[] a = Filled(n * n), b = Filled(n * n), c = new double[n * n];
            return delegate()
            {
                Array.Clear(c, 0, c.Length);
                for (int i = 0; i < n; i++)
                    for (int k = 0; k < n; k++)
                    {
                        double v = a[i * n + k];
                        for (int j = 0; j < n; j++) c[i * n + j] += v * b[k * n + j];
                    }
                Sink = c[n];
                return 2.0 * n * n * n;
            };
        }
        if (kernel == "lu")
        {
            int n = 240;
            double[] original = Filled(n * n);
            for (int i = 0; i < n; i++) original[i * n + i] += n;
            double[] a = new double[n * n];
            return delegate()
            {
                Array.Copy(original, a, a.Length);
                for (int k = 0; k < n; k++)
                {
                    double pivot = a[k * n + k];
                    for (int i = k + 1; i < n; i++)
                    {
                        double f = a[i * n + k] / pivot;
                        for (int j = k + 1; j < n; j++) a[i * n + j] -= f * a[k * n + j];
                    }
                }
                Sink = a[n * n - 1];
                return 2.0 / 3.0 * n * n * n;
            };
        }
        if (kernel == "spmv")
        {
            Matrix m = Grid(side);
            double[] p = Filled(m.n), q = new double[m.n];
            return delegate() { Multiply(m, p, q, 0, m.n); Sink = q[m.n / 2]; return 2.0 * m.values.Length; };
        }
        if (kernel == "triad")
        {
            int n = 4000000;   // 96 MB per thread, far beyond the caches
            double[] a = new double[n], b = Filled(n), c = Filled(n);
            return delegate() { for (int i = 0; i < n; i++) a[i] = b[i] + 3.0 * c[i]; Sink = a[n / 2]; return 24.0 * n; };
        }
        throw new ArgumentException(kernel);
    }

    static double[] Filled(int n)
    {
        double[] v = new double[n];
        for (int i = 0; i < n; i++) v[i] = 1.0 + (i % 7) * 0.1;
        return v;
    }

    // Random pointer chase over `bytes`: nanoseconds per dependent load (one thread). Result: {ns}.
    public static void StartLatency(int bytes, double seconds)
    {
        Reset();
        Thread t = NewThread(delegate()
        {
            try
            {
                int stride = 16, n = bytes / 4 / stride;   // one element per 64 byte cache line
                int[] next = new int[n * stride];
                int[] order = new int[n];
                for (int i = 0; i < n; i++) order[i] = i;
                Random random = new Random(1);
                for (int i = n - 1; i > 0 && !stop; i--) { int j = random.Next(i + 1); int s = order[i]; order[i] = order[j]; order[j] = s; }
                for (int i = 0; i < n; i++) next[order[i] * stride] = order[(i + 1) % n] * stride;
                int at = 0; long loads = 0;
                for (int i = 0; i < n && !stop; i++) at = next[at];       // warm up
                Stopwatch w = Stopwatch.StartNew();
                while (!stop && w.Elapsed.TotalSeconds < seconds) { for (int i = 0; i < 100000; i++) at = next[at]; loads += 100000; }
                Sink = at;
                if (loads > 0) Result = new double[] { w.Elapsed.TotalSeconds * 1e9 / loads };
            }
            catch (Exception e) { Fail(e); }
        });
        threads.Add(t);
        t.Start();
    }
}
'@

# Native calls, compiled only for the disk test: unbuffered and write-through, so the file cache does not answer.
$diskSource = @'
using System;
using System.Diagnostics;
using System.IO;
using System.Runtime.InteropServices;
using System.Threading;

public static class PFDisk3
{
    static volatile bool stop;
    static Thread thread;
    public static double[] Result;
    public static string Error;
    public static void Stop() { stop = true; }
    public static bool Running { get { return thread != null && thread.IsAlive; } }
    public static bool Wait(int milliseconds) { return thread == null || thread.Join(milliseconds); }

    [DllImport("kernel32.dll", SetLastError = true, CharSet = CharSet.Unicode)]
    static extern IntPtr CreateFileW(string name, uint access, uint share, IntPtr sa, uint disposition, uint flags, IntPtr template);
    [DllImport("kernel32.dll", SetLastError = true)] static extern bool ReadFile(IntPtr h, IntPtr buffer, int count, out int done, IntPtr overlapped);
    [DllImport("kernel32.dll", SetLastError = true)] static extern bool WriteFile(IntPtr h, IntPtr buffer, int count, out int done, IntPtr overlapped);
    [DllImport("kernel32.dll", SetLastError = true)] static extern bool SetFilePointerEx(IntPtr h, long distance, IntPtr position, uint method);
    [DllImport("kernel32.dll", SetLastError = true)] static extern bool FlushFileBuffers(IntPtr h);
    [DllImport("kernel32.dll")] static extern bool CloseHandle(IntPtr h);

    const int Chunk = 1 << 20;
    static IOException Win32(string what) { return new IOException(what + " failed, Windows error " + Marshal.GetLastWin32Error()); }

    static IntPtr Open(string path, uint access, uint disposition)
    {
        IntPtr h = CreateFileW(path, access, 0u, IntPtr.Zero, disposition, 0xA0000000u, IntPtr.Zero);  // NO_BUFFERING | WRITE_THROUGH
        if (h.ToInt64() == -1) throw Win32("open");
        return h;
    }

    // Every 4 KB sector starts with its own position, the rest is random: wrong, missing or swapped data is found.
    static void Pattern(byte[] block, long offset, byte[] random)
    {
        Buffer.BlockCopy(random, 0, block, 0, block.Length);
        for (int s = 0; s < block.Length; s += 4096) Buffer.BlockCopy(BitConverter.GetBytes(offset + s), 0, block, s, 8);
    }

    static void Verify(IntPtr buffer, int bytes, long offset, byte[] random)
    {
        for (int s = 0; s < bytes; s += 4096)
        {
            if (Marshal.ReadInt64(buffer, s) != offset + s ||
                Marshal.ReadInt64(buffer, s + 2048) != BitConverter.ToInt64(random, (int)((offset + s) % Chunk) + 2048))
                throw new IOException("data read back differs from data written");
        }
    }

    // Result: {write MB/s, sequential read MB/s, random 4K read latency ms, random 4K IOPS}
    public static void Start(string path, int megabytes, double seconds)
    {
        stop = false; Result = null; Error = null;
        thread = new Thread(delegate()
        {
            try { Result = Run(path, megabytes, seconds); }
            catch (Exception e) { Error = e is IOException ? e.Message : e.GetType().Name; }
        });
        thread.IsBackground = true;
        thread.Priority = ThreadPriority.BelowNormal;
        thread.Start();
    }

    static void Check() { if (stop) throw new IOException("stopped"); }

    static double[] Run(string path, int megabytes, double seconds)
    {
        byte[] random = new byte[Chunk], block = new byte[Chunk];
        new Random(2).NextBytes(random);
        IntPtr raw = Marshal.AllocHGlobal(Chunk + 4096);
        IntPtr buffer = new IntPtr((raw.ToInt64() + 4095) / 4096 * 4096);
        IntPtr h = new IntPtr(-1);
        bool created = false;
        try
        {
            int moved; long written = 0;
            Stopwatch w = new Stopwatch();
            h = Open(path, 0x40000000u, 1u);                                       // write, CREATE_NEW: never overwrites
            created = true;
            for (int i = 0; i < megabytes; i++)
            {
                Check();
                Pattern(block, (long)i * Chunk, random);
                Marshal.Copy(block, 0, buffer, Chunk);
                w.Start();
                if (!WriteFile(h, buffer, Chunk, out moved, IntPtr.Zero)) throw Win32("write");
                w.Stop();
                if (moved != Chunk) throw new IOException("short write");
                written += moved;
            }
            w.Start();
            if (!FlushFileBuffers(h)) throw Win32("flush");
            w.Stop();
            double write = written / 1048576.0 / w.Elapsed.TotalSeconds;
            CloseHandle(h); h = new IntPtr(-1);
            h = Open(path, 0x80000000u, 3u);                                       // read, OPEN_EXISTING
            long total = 0; w = new Stopwatch();
            while (true)
            {
                Check();
                w.Start();
                if (!ReadFile(h, buffer, Chunk, out moved, IntPtr.Zero)) throw Win32("read");
                w.Stop();
                if (moved == 0) break;
                Verify(buffer, moved, total, random);
                total += moved;
            }
            if (total != written) throw new IOException("file size differs from the bytes written");
            double sequential = total / 1048576.0 / w.Elapsed.TotalSeconds;
            Random places = new Random(3); long operations = 0; w = new Stopwatch();
            Stopwatch limit = Stopwatch.StartNew();
            while (limit.Elapsed.TotalSeconds < seconds)
            {
                Check();
                long offset = (long)places.Next(megabytes * 256) * 4096;
                w.Start();
                if (!SetFilePointerEx(h, offset, IntPtr.Zero, 0)) throw Win32("seek");
                if (!ReadFile(h, buffer, 4096, out moved, IntPtr.Zero) || moved != 4096) throw Win32("random read");
                w.Stop();
                Verify(buffer, 4096, offset, random);
                operations++;
            }
            if (operations == 0) throw new IOException("no random read completed");
            double elapsed = w.Elapsed.TotalSeconds;
            return new double[] { write, sequential, 1000.0 * elapsed / operations, operations / elapsed };
        }
        finally
        {
            if (h.ToInt64() != -1) CloseHandle(h);
            Marshal.FreeHGlobal(raw);
            if (created && File.Exists(path)) File.Delete(path);
        }
    }
}
'@

function Get-Median($values) {
    $sorted = @($values | Sort-Object)
    if (-not $sorted.Count) { return $null }
    $half = [int][math]::Floor($sorted.Count / 2)
    if ($sorted.Count % 2) { $sorted[$half] } else { ($sorted[$half - 1] + $sorted[$half]) / 2.0 }
}
function Get-FreeMemoryMB {
    if ($onWindows) { try { return [double](Get-CimInstance Win32_OperatingSystem -Property FreePhysicalMemory).FreePhysicalMemory / 1KB } catch { } }
    $null
}
function Get-FreeDiskMB($path) {
    try { [double](New-Object System.IO.DriveInfo([System.IO.Path]::GetPathRoot($path))).AvailableFreeSpace / 1MB } catch { $null }
}
function Get-PowerFactoryCount { @(Get-Process -Name 'PowerFactory*', 'pfworker*' -ErrorAction SilentlyContinue).Count }
function Get-OwnMemoryMB { $p = [System.Diagnostics.Process]::GetCurrentProcess(); $p.Refresh(); $p.PrivateMemorySize64 / 1MB }

# Why no test may run now; $null when every limit is kept. A value that cannot be read forbids the test.
# $neededMb: memory the next test will take, 0 while it runs.
function Test-Limits($policy, $folder, $elapsedMinutes, $neededMb) {
    if (Get-PowerFactoryCount) { return 'PowerFactory is running; a stress test must not run beside it' }
    $free = Get-FreeMemoryMB
    if ($null -eq $free) { return 'free memory cannot be read' }
    if ($free - $neededMb -lt $policy.min_free_memory_mb) { return "less than $($policy.min_free_memory_mb) MB memory would remain free" }
    if ($neededMb -gt $policy.max_memory_mb -or (Get-OwnMemoryMB) -gt $policy.max_memory_mb) { return "memory limit of $($policy.max_memory_mb) MB" }
    $disk = Get-FreeDiskMB $folder
    if ($null -eq $disk) { return 'free disk space cannot be read' }
    if ($disk -lt $policy.min_free_disk_mb) { return "less than $($policy.min_free_disk_mb) MB free on the drive" }
    if ($elapsedMinutes -ge $policy.max_benchmark_minutes) { return "time limit of $($policy.max_benchmark_minutes) minutes" }
    $null
}
# Thread counts to test: the requested ones up to the CPU limit, which keeps processors free for the system.
function Get-ThreadCounts($requested, $usable, $policy) {
    $cap = [math]::Min($usable - $policy.reserved_processors, $policy.max_threads)
    $counts = @($requested -split '[,; ]+' | Where-Object { $_ } | ForEach-Object { [int]$_ })
    if (@($counts | Where-Object { $_ -gt $cap }).Count) { $counts += $cap }
    @($counts | Where-Object { $_ -ge 1 -and $_ -le $cap } | Sort-Object -Unique)
}

# Waits for a started test and watches the limits the whole time; aborts the whole benchmark when one is broken.
function Wait-Guarded($engine, $policy, $folder, $clock) {
    try {
        while ($engine::Running) {
            Start-Sleep -Milliseconds 500
            $reason = Test-Limits $policy $folder $clock.Elapsed.TotalMinutes 0
            if ($reason) { throw "LIMIT: $reason" }
        }
    } finally {
        $engine::Stop()
        if (-not $engine::Wait(30000)) { throw 'LIMIT: test threads did not end; close this PowerShell window.' }
    }
}
function Assert-Limits($policy, $folder, $clock, $neededMb) {
    $reason = Test-Limits $policy $folder $clock.Elapsed.TotalMinutes $neededMb
    if ($reason) { throw "LIMIT: $reason" }
}
if ($DefineOnly) { return }

$logRoot = $null
try {
    $policy = Read-Policy (Join-Path $PSScriptRoot 'policy.json')
    if (-not $OutputFolder) { $OutputFolder = [Environment]::ExpandEnvironmentVariables(@($policy.approved_output_roots)[0]) }
    $OutputFolder = Get-ApprovedFolder $OutputFolder $policy
    $logRoot = $OutputFolder
    if ($DiskTest -and -not $policy.allow_disk_test) { throw 'the disk test is not allowed by policy.json ("allow_disk_test")' }
    if ($DiskTest -and -not $onWindows) { throw 'the disk test uses Windows functions' }
    $logical = [Environment]::ProcessorCount
    $usable = $logical
    try {
        $mask = [int64][System.Diagnostics.Process]::GetCurrentProcess().ProcessorAffinity
        $allowed = [Convert]::ToString($mask, 2).Replace('0', '').Length
        if ($allowed -ge 1 -and $allowed -lt $usable) { $usable = $allowed }
    } catch { }
    $counts = @(Get-ThreadCounts $Threads $usable $policy)
    if (-not $counts) { throw "no thread count is allowed: $usable usable processors, $($policy.reserved_processors) reserved" }
    $reason = Test-Limits $policy $OutputFolder 0 0
    if ($reason) { throw $reason }
    try {
        if (-not ('PFBench3' -as [type])) { Add-Type -TypeDefinition $source }
        if ($DiskTest -and -not ('PFDisk3' -as [type])) { Add-Type -TypeDefinition $diskSource }
    } catch { throw 'compiling the test code is blocked (AppLocker, WDAC or antivirus). It is not worked around; ask IT.' }
    # One benchmark at a time on this output folder.
    Assert-PlainFile (Join-Path $OutputFolder 'benchmark.lock')
    $lock = [System.IO.File]::Open((Join-Path $OutputFolder 'benchmark.lock'), [System.IO.FileMode]::OpenOrCreate, [System.IO.FileAccess]::ReadWrite, [System.IO.FileShare]::None)
} catch {
    if ($logRoot) { Write-SecurityLog $logRoot 'refused' $_.Exception.Message }
    Write-Error "Not started: $($_.Exception.Message)" -ErrorAction Continue
    exit 2
}

$results = New-Object System.Collections.ArrayList
$latency = New-Object System.Collections.ArrayList
$disk = $null
$aborted = 'interrupted'
$clock = [System.Diagnostics.Stopwatch]::StartNew()
$startFree = Get-FreeMemoryMB
Write-SecurityLog $OutputFolder 'stress test started' "up to $($counts[-1]) threads"
try {
    foreach ($kernel in 'float64', 'matmul', 'lu', 'spmv', 'triad') {
        foreach ($count in $counts) {
            $perThread = switch ($kernel) { 'triad' { 96 } 'spmv' { $GridSide * $GridSide * 90 / 1MB } default { 1 } }
            $rates = @(for ($i = 0; $i -lt $Repeats; $i++) {
                Assert-Limits $policy $OutputFolder $clock ($perThread * $count)
                [PFBench3]::Start($kernel, $count, $Seconds, $GridSide)
                Wait-Guarded ([PFBench3]) $policy $OutputFolder $clock
                if ([PFBench3]::Error) { throw "test failed: $([PFBench3]::Error)" }
                [PFBench3]::Rate() / 1e9
            })
            $unit = 'GFLOP/s'; if ($kernel -eq 'triad') { $unit = 'GB/s' }
            $sorted = @($rates | Sort-Object)
            $r = [ordered]@{ kernel = $kernel; mode = 'independent'; threads = $count; unit = $unit
                median = (Get-Median $rates); min = $sorted[0]; max = $sorted[-1]; values = $rates }
            [void]$results.Add($r)
            Write-Host ('{0,-8} independent {1,3} threads: {2,9:N2} {3}' -f $kernel, $count, $r.median, $unit)
        }
    }
    # One shared sparse system: time per solve of 200 preconditioned CG iterations.
    $reference = $null
    foreach ($count in $counts) {
        $times = @(); $residual = $null
        for ($i = 0; $i -lt $Repeats; $i++) {
            Assert-Limits $policy $OutputFolder $clock ($GridSide * $GridSide * 140 / 1MB)
            [PFBench3]::StartShared($count, $Seconds, $GridSide, 200)
            Wait-Guarded ([PFBench3]) $policy $OutputFolder $clock
            $v = [PFBench3]::Result
            if ([PFBench3]::Error -or -not $v -or $v[1] -lt 1) { throw "shared solver failed: $([PFBench3]::Error)" }
            $times += $v[0] / $v[1]; $residual = $v[2]
        }
        if ($null -eq $reference) { $reference = $residual }
        $equal = [math]::Abs($residual - $reference) -le 1e-9 * [math]::Max(1.0, [math]::Abs($reference))
        $sorted = @($times | Sort-Object)
        $r = [ordered]@{ kernel = 'pcg'; mode = 'shared'; threads = $count; unit = 's per solve'; unknowns = $GridSide * $GridSide
            median = (Get-Median $times); min = $sorted[0]; max = $sorted[-1]; values = $times; residual = $residual; same_result = $equal }
        [void]$results.Add($r)
        $note = ''; if (-not $equal) { $note = '  RESULT DIFFERS' }
        Write-Host ('pcg      shared      {0,3} threads: {1,9:N4} s per solve{2}' -f $count, $r.median, $note)
    }
    foreach ($kb in 32, 256, 2048, 16384, 131072) {
        $values = @(for ($i = 0; $i -lt $Repeats; $i++) {
            Assert-Limits $policy $OutputFolder $clock (2 * $kb / 1KB)
            [PFBench3]::StartLatency($kb * 1024, $Seconds)
            Wait-Guarded ([PFBench3]) $policy $OutputFolder $clock
            if ([PFBench3]::Error -or -not [PFBench3]::Result) { throw "latency test failed: $([PFBench3]::Error)" }
            [PFBench3]::Result[0]
        })
        $ns = Get-Median $values
        Write-Host ('latency {0,7} KB: {1,7:N1} ns' -f $kb, $ns)
        [void]$latency.Add([ordered]@{ kb = $kb; ns = $ns })
    }
    if ($DiskTest) {
        $file = Join-Path $OutputFolder ('disktest_{0}.tmp' -f [guid]::NewGuid().ToString('N'))
        try {
            if ((Get-FreeDiskMB $OutputFolder) - $DiskMB -lt $policy.min_free_disk_mb) { throw 'LIMIT: not enough free disk space for the test file' }
            Write-SecurityLog $OutputFolder 'disk test started' "$DiskMB MB"
            $runs = @(for ($i = 0; $i -lt $Repeats; $i++) {
                Assert-Limits $policy $OutputFolder $clock 2
                [PFDisk3]::Start($file, $DiskMB, $Seconds)
                Wait-Guarded ([PFDisk3]) $policy $OutputFolder $clock
                if ([PFDisk3]::Error -or -not [PFDisk3]::Result) { throw "disk test failed: $([PFDisk3]::Error)" }
                , [PFDisk3]::Result
            })
            $disk = [ordered]@{ status = 'ok'; megabytes = $DiskMB; verified = $true
                write_mb_s = (Get-Median @($runs | ForEach-Object { $_[0] })); read_mb_s = (Get-Median @($runs | ForEach-Object { $_[1] }))
                random_4k_ms = (Get-Median @($runs | ForEach-Object { $_[2] })); random_4k_iops = (Get-Median @($runs | ForEach-Object { $_[3] })) }
            Write-Host ('disk: write {0:N0} MB/s, read {1:N0} MB/s, 4K {2:N2} ms' -f $disk.write_mb_s, $disk.read_mb_s, $disk.random_4k_ms)
        } finally {
            if (Test-Path -LiteralPath $file) { Remove-Item -LiteralPath $file -Force }
            if (Test-Path -LiteralPath $file) { Write-Warning "The test file could not be removed: $file" }
        }
    }
    $aborted = $null
} catch {
    $aborted = ("$($_.Exception.Message)" -replace '^LIMIT: ', '').Replace($OutputFolder, '<folder>')
    Write-Warning "Benchmark stopped: $aborted"
} finally {
    if ('PFBench3' -as [type]) { [PFBench3]::Stop(); $null = [PFBench3]::Wait(30000) }
    $environment = [ordered]@{ script_version = $version; powershell = $PSVersionTable.PSVersion.ToString(); clr = [Environment]::Version.ToString()
        process_64bit = [Environment]::Is64BitProcess; logical = $logical; usable = $usable; cpu = $null; hypervisor = $null
        free_mb_start = $startFree; duration_s = $clock.Elapsed.TotalSeconds; finished = (Get-Date -Format 's') }
    if ($onWindows) {
        try { $environment.cpu = (Get-CimInstance Win32_Processor | Select-Object -First 1).Name } catch { }
        try { $environment.hypervisor = (Get-CimInstance Win32_ComputerSystem).HypervisorPresent } catch { }
    }
    $parameters = [ordered]@{ threads = $counts; seconds = $Seconds; repeats = $Repeats; grid_side = $GridSide; disk_test = [bool]$DiskTest
        max_memory_mb = $policy.max_memory_mb; min_free_memory_mb = $policy.min_free_memory_mb; max_minutes = $policy.max_benchmark_minutes }
    $out = Join-Path $OutputFolder ('bench_{0}_{1}_{2}.json' -f $Label, (Get-Date -Format 'yyyyMMdd-HHmmss'), [guid]::NewGuid().ToString('N').Substring(0, 6))
    $data = [ordered]@{ label = $Label; logical = $logical; aborted = $aborted; environment = $environment; parameters = $parameters
        kernels = @($results); latency = @($latency); disk = $disk }
    $stream = New-Object System.IO.FileStream($out, [System.IO.FileMode]::CreateNew)     # never overwrites
    $bytes = $utf8.GetBytes(($data | ConvertTo-Json -Depth 5))
    try { $stream.Write($bytes, 0, $bytes.Length) } finally { $stream.Dispose() }
    $why = $aborted; if (-not $why) { $why = 'complete' }
    Write-SecurityLog $OutputFolder 'stress test ended' $why
    $lock.Dispose()
    Write-Host "Written: $out"
}
if ($aborted) { exit 3 }
