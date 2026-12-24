<#
Synthetic benchmarks of this machine, independent of PowerFactory. Kernels are compiled C# (Add-Type).

Two kinds of results, never to be mixed:
  independent  every thread solves its OWN problem: throughput of the machine (like many contingencies at once)
  shared       all threads solve ONE sparse system together (preconditioned CG): how one solve scales

  .\Invoke-HardwareBenchmark.ps1 -Label vm8              # threads 1,2,4,8,... up to the usable processors
  .\Invoke-HardwareBenchmark.ps1 -Seconds 10 -Repeats 5 -SkipDisk

Do not run it while a calculation is running. Threads run below normal priority.
Keep this file pure ASCII: Windows PowerShell 5.1 reads a file without byte order mark as ANSI.
#>
[CmdletBinding()]
param(
    [string]$Label = 'bench',
    [string[]]$Threads = @('1', '2', '4', '8', '16', '32', '48'),   # also '1,2,4', as "powershell -File" passes it
    [ValidateRange(1, 600)][int]$Seconds = 3,
    [ValidateRange(1, 20)][int]$Repeats = 3,
    [ValidateRange(50, 2000)][int]$GridSide = 245,          # sparse system with GridSide^2 unknowns
    [ValidateRange(16, 4096)][int]$DiskMB = 512,
    [ValidateRange(64, 1048576)][int]$MinFreeMB = 2048,     # stop a test when less memory than this is free
    [ValidateRange(64, 1048576)][int]$MaxMemoryMB = 8192,   # upper limit for the memory of one test
    [ValidateRange(1, 1440)][int]$MaxMinutes = 60,
    [string]$OutputRoot = (Join-Path $HOME 'PFPerf'),
    [switch]$SkipDisk,
    [switch]$Force,              # run although PowerFactory is calculating
    [switch]$DefineOnly          # only define the functions and compile (used by the tests)
)
$ErrorActionPreference = 'Stop'
$onWindows = [Environment]::OSVersion.Platform -eq 'Win32NT'
$version = '2.0'

$source = @'
using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Runtime.InteropServices;
using System.Threading;

public static class PFBench2
{
    static volatile bool stop;
    static volatile bool go;
    static volatile string error;
    static List<Thread> threads = new List<Thread>();
    static double[] done;
    static double[] spent;
    public static double Sink;

    public static void Stop() { stop = true; }
    public static string Error { get { return error; } }
    public static bool Running { get { foreach (Thread t in threads) if (t.IsAlive) return true; return false; } }

    static void Fail(Exception e) { error = e.GetType().Name + ": " + e.Message; stop = true; }

    static Thread NewThread(ThreadStart body)
    {
        Thread t = new Thread(body);
        t.IsBackground = true;
        t.Priority = ThreadPriority.BelowNormal;
        return t;
    }

    // ---- independent: every thread has its own data and works until the time is over ----
    public static void Start(string kernel, int count, double seconds, int side)
    {
        stop = false; go = false; error = null;
        done = new double[count]; spent = new double[count];
        threads = new List<Thread>();
        CountdownEvent ready = new CountdownEvent(count);
        for (int i = 0; i < count; i++)
        {
            int index = i;
            threads.Add(NewThread(delegate()
            {
                try
                {
                    Func<double> unit = null;
                    try { unit = Make(kernel, side); unit(); } finally { ready.Signal(); }   // one unmeasured unit
                    while (!go && !stop) Thread.Sleep(1);
                    Stopwatch w = Stopwatch.StartNew();
                    double work = 0;
                    while (!stop && w.Elapsed.TotalSeconds < seconds) work += unit();
                    done[index] = work; spent[index] = w.Elapsed.TotalSeconds;
                }
                catch (Exception e) { Fail(e); }
            }));
            threads[i].Start();
        }
        // The caller keeps watching memory while the threads set up their data.
        Thread starter = NewThread(delegate() { ready.Wait(); go = true; });
        threads.Add(starter);
        starter.Start();
    }

    public static double Rate()
    {
        double rate = 0;
        for (int i = 0; i < done.Length; i++) if (spent[i] > 0) rate += done[i] / spent[i];
        return rate;
    }

    class Matrix
    {
        public int n; public int[] rows; public int[] columns; public double[] values;
    }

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
    // Returns {seconds for all solves, solves, residual norm of the last solve}.
    public static double[] Shared(int count, double seconds, int side, int iterations)
    {
        stop = false; error = null;
        Matrix m = Grid(side);
        int n = m.n;
        double[] x = new double[n], r = new double[n], p = new double[n], q = new double[n], z = new double[n];
        const int Block = 1024;                     // reductions per block: same result for any thread count
        int blocks = (n + Block - 1) / Block;
        double[] partial = new double[blocks];
        double alpha = 0, beta = 0, rz = 0, residual = 0;
        int solves = 0, warm = 1;
        bool more = true;
        Stopwatch watch = new Stopwatch();
        Barrier barrier = new Barrier(count);
        threads = new List<Thread>();
        for (int w = 0; w < count; w++)
        {
            int index = w;
            int first = blocks * index / count, last = blocks * (index + 1) / count;
            int from = first * Block, to = Math.Min(n, last * Block);
            threads.Add(NewThread(delegate()
            {
                try
                {
                    while (more)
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
                        if (index == 0) { rz = 0; for (int b = 0; b < blocks; b++) rz += partial[b]; }
                        barrier.SignalAndWait();
                        for (int step = 0; step < iterations; step++)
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
                            barrier.SignalAndWait();
                        }
                        if (index == 0)
                        {
                            double s = 0; for (int i = 0; i < n; i++) s += r[i] * r[i];
                            residual = Math.Sqrt(s);
                            if (warm > 0) { warm--; watch.Start(); }          // the first solve warms up the JIT
                            else solves++;
                            more = !stop && (solves == 0 || watch.Elapsed.TotalSeconds < seconds);
                        }
                        barrier.SignalAndWait();
                    }
                }
                catch (Exception e) { Fail(e); more = false; barrier.RemoveParticipant(); }
            }));
        }
        foreach (Thread t in threads) t.Start();
        foreach (Thread t in threads) t.Join();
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

    // Random pointer chase over `bytes`: nanoseconds per dependent load (one thread).
    public static double Latency(int bytes, double seconds)
    {
        stop = false;
        int stride = 16, n = bytes / 4 / stride;   // one element per 64 byte cache line
        int[] next = new int[n * stride];
        int[] order = new int[n];
        for (int i = 0; i < n; i++) order[i] = i;
        Random random = new Random(1);
        for (int i = n - 1; i > 0; i--) { int j = random.Next(i + 1); int t = order[i]; order[i] = order[j]; order[j] = t; }
        for (int i = 0; i < n; i++) next[order[i] * stride] = order[(i + 1) % n] * stride;
        int at = 0; long loads = 0;
        for (int i = 0; i < n; i++) at = next[at];       // warm up
        Stopwatch w = Stopwatch.StartNew();
        while (!stop && w.Elapsed.TotalSeconds < seconds) { for (int i = 0; i < 100000; i++) at = next[at]; loads += 100000; }
        Sink = at;
        return w.Elapsed.TotalSeconds * 1e9 / loads;
    }

    // ---- disk (Windows only): unbuffered and write-through, so the file cache does not answer ----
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
        if (h.ToInt64() == -1) throw Win32("open " + path);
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
                throw new IOException("data read back differs from data written at byte " + (offset + s));
        }
    }

    // {write MB/s, sequential read MB/s, random 4K read latency ms, random 4K IOPS, MB written and verified}
    public static double[] Disk(string path, int megabytes, double seconds)
    {
        stop = false;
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
            h = Open(path, 0x40000000u, 1u);                                       // write, CREATE_NEW
            created = true;
            for (int i = 0; i < megabytes; i++)
            {
                if (stop) throw new OperationCanceledException("disk test stopped");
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
                w.Start();
                if (!ReadFile(h, buffer, Chunk, out moved, IntPtr.Zero)) throw Win32("read");
                w.Stop();
                if (moved == 0) break;
                Verify(buffer, moved, total, random);
                total += moved;
            }
            if (total != written) throw new IOException("file has " + total + " bytes instead of " + written);
            double sequential = total / 1048576.0 / w.Elapsed.TotalSeconds;
            Random places = new Random(3); long operations = 0; w = new Stopwatch();
            Stopwatch limit = Stopwatch.StartNew();
            while (limit.Elapsed.TotalSeconds < seconds && !stop)
            {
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
            return new double[] { write, sequential, 1000.0 * elapsed / operations, operations / elapsed, written / 1048576.0 };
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
if (-not ('PFBench2' -as [type])) { Add-Type -TypeDefinition $source }

function Get-Median($values) {
    $sorted = @($values | Sort-Object)
    if (-not $sorted.Count) { return $null }
    $half = [int][math]::Floor($sorted.Count / 2)
    if ($sorted.Count % 2) { $sorted[$half] } else { ($sorted[$half - 1] + $sorted[$half]) / 2.0 }
}
function Get-FreeMB {
    if ($onWindows) { try { return [double](Get-CimInstance Win32_OperatingSystem -Property FreePhysicalMemory).FreePhysicalMemory / 1KB } catch { } }
    $null
}
# Estimated memory of one independent test in MB.
function Get-KernelMB($kernel, $count, $side) {
    $per = switch ($kernel) { 'triad' { 96 } 'spmv' { $side * $side * 90 / 1MB } default { 1 } }
    [double]($per * $count)
}
function Test-Memory($neededMb) {
    $free = Get-FreeMB
    if ($neededMb -gt $MaxMemoryMB) { return "needs $([int]$neededMb) MB, limit -MaxMemoryMB $MaxMemoryMB" }
    if ($null -ne $free -and $free - $neededMb -lt $MinFreeMB) { return "needs $([int]$neededMb) MB, only $([int]$free) MB free" }
    $null
}
if ($DefineOnly) { return }

$logical = [Environment]::ProcessorCount
$usable = $logical
try {
    $mask = [int64][System.Diagnostics.Process]::GetCurrentProcess().ProcessorAffinity
    $allowed = [Convert]::ToString($mask, 2).Replace('0', '').Length
    if ($allowed -ge 1 -and $allowed -lt $usable) { $usable = $allowed }
} catch { }
$counts = @($Threads -split '[,; ]+' | Where-Object { $_ } | ForEach-Object { [int]$_ } |
    Where-Object { $_ -ge 1 -and $_ -le $usable } | Sort-Object -Unique)
if (-not $counts) { throw "No usable thread count: this process may use $usable processors." }

$busy = @(Get-Process -Name 'PowerFactory*', 'pfworker*' -ErrorAction SilentlyContinue)
if ($busy -and -not $Force) {
    $before = ($busy | ForEach-Object { try { $_.TotalProcessorTime.TotalSeconds } catch { 0 } } | Measure-Object -Sum).Sum
    Start-Sleep -Seconds 2
    $after = ($busy | ForEach-Object { $_.Refresh(); try { $_.TotalProcessorTime.TotalSeconds } catch { 0 } } | Measure-Object -Sum).Sum
    if (($after - $before) / 2 -gt 0.5) { throw 'PowerFactory is calculating. Run the benchmark afterwards (or use -Force).' }
}

New-Item -ItemType Directory -Force -Path $OutputRoot | Out-Null
$results = New-Object System.Collections.ArrayList
$skipped = New-Object System.Collections.ArrayList
$overall = [System.Diagnostics.Stopwatch]::StartNew()
$startFree = Get-FreeMB
if ($null -eq $startFree) { Write-Warning 'Free memory cannot be read here; only -MaxMemoryMB limits the tests.' }

function Add-Skip($kernel, $count, $reason) {
    [void]$skipped.Add([ordered]@{ kernel = $kernel; threads = $count; reason = $reason })
    Write-Warning "$kernel with $count threads not measured: $reason"
}
function Test-Time { if ($overall.Elapsed.TotalMinutes -ge $MaxMinutes) { "time limit of $MaxMinutes minutes reached" } }

# Runs one independent test and watches the memory while it runs; returns the rate or throws.
function Invoke-Independent($kernel, $count) {
    try {
        [PFBench2]::Start($kernel, $count, $Seconds, $GridSide)
        $check = [System.Diagnostics.Stopwatch]::StartNew()
        while ([PFBench2]::Running) {
            Start-Sleep -Milliseconds 100
            if ($check.ElapsedMilliseconds -ge 1000) {
                $check.Restart()
                $free = Get-FreeMB
                if ($null -ne $free -and $free -lt $MinFreeMB) { throw "stopped: only $([int]$free) MB free" }
            }
        }
        if ([PFBench2]::Error) { throw [PFBench2]::Error }
        [PFBench2]::Rate()
    } finally {
        [PFBench2]::Stop()
        while ([PFBench2]::Running) { Start-Sleep -Milliseconds 20 }
    }
}

foreach ($kernel in 'float64', 'matmul', 'lu', 'spmv', 'triad') {
    foreach ($count in $counts) {
        $reason = Test-Time
        if (-not $reason) { $reason = Test-Memory (Get-KernelMB $kernel $count $GridSide) }
        if ($reason) { Add-Skip $kernel $count $reason; continue }
        try {
            $rates = @(for ($i = 0; $i -lt $Repeats; $i++) { (Invoke-Independent $kernel $count) / 1e9 })
        } catch { Add-Skip $kernel $count "$($_.Exception.Message)"; continue }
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
    $reason = Test-Time
    if (-not $reason) { $reason = Test-Memory ($GridSide * $GridSide * 140 / 1MB) }
    if ($reason) { Add-Skip 'pcg' $count $reason; continue }
    $times = @(); $residual = $null
    try {
        for ($i = 0; $i -lt $Repeats; $i++) {
            $v = [PFBench2]::Shared($count, $Seconds, $GridSide, 200)
            if ([PFBench2]::Error) { throw [PFBench2]::Error }
            if ($v[1] -lt 1) { throw 'no solve completed' }
            $times += $v[0] / $v[1]; $residual = $v[2]
        }
    } catch { Add-Skip 'pcg' $count "$($_.Exception.Message)"; continue }
    if ($null -eq $reference) { $reference = $residual }
    $equal = [math]::Abs($residual - $reference) -le 1e-9 * [math]::Max(1.0, [math]::Abs($reference))
    $sorted = @($times | Sort-Object)
    $r = [ordered]@{ kernel = 'pcg'; mode = 'shared'; threads = $count; unit = 's per solve'; unknowns = $GridSide * $GridSide
        median = (Get-Median $times); min = $sorted[0]; max = $sorted[-1]; values = $times; residual = $residual; same_result = $equal }
    [void]$results.Add($r)
    $note = ''; if (-not $equal) { $note = '  RESULT DIFFERS' }
    Write-Host ('pcg      shared      {0,3} threads: {1,9:N4} s per solve{2}' -f $count, $r.median, $note)
}

$latency = @(foreach ($kb in 32, 256, 2048, 16384, 131072) {
    if ((Test-Time) -or (Test-Memory (2 * $kb / 1KB))) { continue }
    $values = @(for ($i = 0; $i -lt $Repeats; $i++) { [PFBench2]::Latency($kb * 1024, $Seconds) })
    $ns = Get-Median $values
    Write-Host ('latency {0,7} KB: {1,7:N1} ns' -f $kb, $ns)
    [ordered]@{ kb = $kb; ns = $ns }
})

$disk = $null
if (-not $SkipDisk) {
    if (-not $onWindows) { $disk = [ordered]@{ status = 'not measured'; reason = 'the disk test uses Windows functions' } }
    else {
        $file = Join-Path $OutputRoot ('disktest_{0}.tmp' -f [guid]::NewGuid().ToString('N'))
        try {
            $root = [System.IO.Path]::GetPathRoot([System.IO.Path]::GetFullPath($file))
            if ($root.StartsWith('\\')) { throw 'network paths are not tested; choose a local -OutputRoot' }
            if ((New-Object System.IO.DriveInfo($root)).AvailableFreeSpace -lt 4 * $DiskMB * 1MB) { throw 'not enough free disk space' }
            $runs = @(for ($i = 0; $i -lt $Repeats; $i++) { , [PFBench2]::Disk($file, $DiskMB, $Seconds) })
            $disk = [ordered]@{ status = 'ok'; path = $OutputRoot; megabytes = $DiskMB; verified = $true
                write_mb_s = (Get-Median @($runs | ForEach-Object { $_[0] })); read_mb_s = (Get-Median @($runs | ForEach-Object { $_[1] }))
                random_4k_ms = (Get-Median @($runs | ForEach-Object { $_[2] })); random_4k_iops = (Get-Median @($runs | ForEach-Object { $_[3] })) }
            Write-Host ('disk: write {0:N0} MB/s, read {1:N0} MB/s, 4K {2:N2} ms' -f $disk.write_mb_s, $disk.read_mb_s, $disk.random_4k_ms)
        } catch {
            $disk = [ordered]@{ status = 'failed'; reason = "$($_.Exception.Message)" }
            Write-Warning "Disk test failed: $($_.Exception.Message)"
        }
    }
}

$environment = [ordered]@{ script_version = $version; powershell = $PSVersionTable.PSVersion.ToString(); clr = [Environment]::Version.ToString()
    os = [Environment]::OSVersion.VersionString; process_64bit = [Environment]::Is64BitProcess; logical = $logical; usable = $usable
    cpu = $env:PROCESSOR_IDENTIFIER; hypervisor = $null; power_plan = $null; free_mb_start = $startFree; free_mb_end = (Get-FreeMB)
    duration_s = $overall.Elapsed.TotalSeconds; finished = (Get-Date -Format 's') }
if ($onWindows) {
    try { $environment.cpu = (Get-CimInstance Win32_Processor | Select-Object -First 1).Name } catch { }
    try { $environment.hypervisor = (Get-CimInstance Win32_ComputerSystem).HypervisorPresent } catch { }
    try { $environment.power_plan = (powercfg /getactivescheme | Out-String).Trim() } catch { }
}
$parameters = [ordered]@{ threads = $counts; seconds = $Seconds; repeats = $Repeats; grid_side = $GridSide; disk_mb = $DiskMB
    min_free_mb = $MinFreeMB; max_memory_mb = $MaxMemoryMB; max_minutes = $MaxMinutes }
$out = Join-Path $OutputRoot ('bench_{0}_{1}.json' -f ($Label -replace '[^\w-]', '_'), (Get-Date -Format 'yyyyMMdd-HHmmss'))
$data = [ordered]@{ label = $Label; logical = $logical; environment = $environment; parameters = $parameters
    kernels = @($results); skipped = @($skipped); latency = $latency; disk = $disk }
[System.IO.File]::WriteAllText($out, ($data | ConvertTo-Json -Depth 5), (New-Object System.Text.UTF8Encoding($false)))
Write-Host "Written: $out"
