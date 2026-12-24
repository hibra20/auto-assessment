<#
Records system and PowerFactory load once per interval while a calculation runs.
Reads only; changes nothing in Windows or PowerFactory. No administrator rights needed.

  .\Monitor-PowerFactory.ps1 -Label vm8                        # every 5 seconds
  .\Monitor-PowerFactory.ps1 -Label vm8 -IntervalSeconds 1 -Calculation ldf
  Keys while running:  B = calculation begins, E = calculation ends, Q = quit (Ctrl+C works too).

Windows PowerShell 5.1 and PowerShell 7. Windows counters are read through WMI classes, whose names are the
same on German and English Windows. An empty field means "not measured"; 0 means measured and zero.

Keep this file pure ASCII: Windows PowerShell 5.1 reads a file without byte order mark as ANSI.
#>
[CmdletBinding()]
param(
    [string]$Label = 'run',
    [ValidateRange(1, 60)][int]$IntervalSeconds = 5,
    [ValidateRange(100, 5000)][int]$PollMilliseconds = 500,
    [string[]]$ProcessName = @('PowerFactory*', 'pfworker*'),
    [string]$Calculation = 'manual',
    [string]$OutputRoot = (Join-Path $HOME 'PFPerf'),
    [ValidateRange(0, 604800)][int]$DurationSeconds = 0,
    [switch]$DefineOnly          # only define the functions (used by the tests)
)
$ErrorActionPreference = 'Stop'
$inv = [System.Globalization.CultureInfo]::InvariantCulture
$utf8 = New-Object System.Text.UTF8Encoding($false)
$onWindows = [Environment]::OSVersion.Platform -eq 'Win32NT'
$warned = @{}

function Format-Value($v) {
    if ($null -eq $v) { '' }
    elseif ($v -is [double] -or $v -is [single] -or $v -is [decimal]) { ([double]$v).ToString('0.####', $inv) }
    else { $text = [string]$v; if ($text.IndexOfAny([char[]]',"') -ge 0) { '"' + $text.Replace('"', '""') + '"' } else { $text } }
}
# A source that is missing or denied is reported once and leaves its columns empty.
function Read-Safe($name, [scriptblock]$query) {
    try { & $query } catch {
        if (-not $warned.ContainsKey($name)) { $warned[$name] = $_.Exception.Message; Write-Warning "$name not available: $($_.Exception.Message)" }
    }
}
function Test-ProcessName([string]$name) {
    foreach ($pattern in $ProcessName) { if ($name -like $pattern -or ($name -replace '\.exe$', '') -like $pattern) { return $true } }
    $false
}

# Start of a process in whole seconds. WMI cuts the start time to microseconds, .NET does not: both must give
# the same key, or one process is counted twice.
function Get-StartKey([datetime]$start) { [long][math]::Floor($start.ToUniversalTime().Ticks / 10000000) }

# Ids of the PowerFactory processes: matching names, processes already tracked, and all their descendants at any
# depth. $table: objects with Id, ParentId, Name, Start (Get-StartKey, $null if unknown).
function Get-RelatedIds($table, $tracked) {
    $byId = @{}
    foreach ($p in $table) { $byId[$p.Id] = $p }
    $related = @{}
    foreach ($p in $table) {
        if ((Test-ProcessName $p.Name) -or $tracked.ContainsKey("$($p.Id)|$($p.Start)")) { $related[$p.Id] = $true }
    }
    do {
        $grew = $false
        foreach ($p in $table) {
            if ($related.ContainsKey($p.Id) -or $null -eq $p.ParentId -or -not $related.ContainsKey($p.ParentId)) { continue }
            # A parent id that was given to a newer process is not the parent.
            $parent = $byId[$p.ParentId]
            if ($null -ne $parent.Start -and $null -ne $p.Start -and $parent.Start -gt $p.Start) { continue }
            $related[$p.Id] = $true; $grew = $true
        }
    } while ($grew)
    @($related.Keys)
}

# CPU seconds used since the last call. $state: "id|start" -> CPU seconds at that time; $current: the same for the
# processes now (for an exited process its final value). A process that is new and started inside the interval
# counts completely; one that was already running when first seen counts from now on. Returns $null without history.
function Get-CpuDelta($state, $current, $startTicks, $intervalStartTicks) {
    $delta = 0.0
    foreach ($key in $current.Keys) {
        $now = $current[$key]
        if ($null -eq $now) { continue }
        if ($state.ContainsKey($key)) { $delta += [math]::Max(0.0, $now - $state[$key]) }
        elseif ($null -ne $intervalStartTicks -and $null -ne $startTicks[$key] -and $startTicks[$key] -ge $intervalStartTicks) { $delta += $now }
    }
    if ($null -eq $intervalStartTicks) { return $null }
    $delta
}

if ($DefineOnly) { return }

$run = Join-Path $OutputRoot ('{0}_{1}' -f (Get-Date -Format 'yyyyMMdd-HHmmss'), ($Label -replace '[^\w-]', '_'))
New-Item -ItemType Directory -Force -Path $run | Out-Null
$writers = @{}
function New-Table($name, $header) {
    $writers[$name] = New-Object System.IO.StreamWriter((Join-Path $run $name), $false, $utf8, 65536)
    $writers[$name].WriteLine($header)
}
function Add-Row($name, $values) { $writers[$name].WriteLine((($values | ForEach-Object { Format-Value $_ }) -join ',')) }
# markers.csv is also written by pf_benchmark.py, so it is never held open here.
function Add-Marker($event_, $label_) {
    [System.IO.File]::AppendAllText((Join-Path $run 'markers.csv'), ('{0},{1},{2},key' -f (Format-Value (Get-Epoch)), $event_, (Format-Value $label_)) + "`r`n", $utf8)
}
function Get-Epoch { [DateTimeOffset]::UtcNow.ToUnixTimeMilliseconds() / 1000.0 }
function Get-Cim($class, $filter, $properties) {
    $arguments = @{ ClassName = $class }
    if ($filter) { $arguments.Filter = $filter }
    if ($properties) { $arguments.Property = $properties }
    Get-CimInstance @arguments
}

# One snapshot of all processes: one query gives parents, CPU time, memory and I/O.
$useCim = $onWindows
function Get-ProcessTable {
    if ($useCim) {
        $rows = Read-Safe 'process table' {
            Get-Cim Win32_Process $null @('ProcessId', 'ParentProcessId', 'Name', 'CreationDate', 'KernelModeTime', 'UserModeTime', 'WorkingSetSize', 'PrivatePageCount', 'PeakWorkingSetSize', 'ThreadCount', 'ReadTransferCount', 'WriteTransferCount', 'PageFaults')
        }
        if ($rows) {
            return @($rows | ForEach-Object {
                $start = $null; if ($_.CreationDate) { $start = Get-StartKey $_.CreationDate }
                [pscustomobject]@{ Id = [int]$_.ProcessId; ParentId = [int]$_.ParentProcessId; Name = $_.Name; Start = $start
                    Cpu = ([double]$_.KernelModeTime + [double]$_.UserModeTime) / 1e7
                    Ws = [double]$_.WorkingSetSize / 1MB; Private = [double]$_.PrivatePageCount / 1MB
                    Peak = [double]$_.PeakWorkingSetSize / 1KB; Threads = [int]$_.ThreadCount
                    Read = [double]$_.ReadTransferCount; Write = [double]$_.WriteTransferCount; Faults = [double]$_.PageFaults }
            })
        }
    }
    @(Get-Process | ForEach-Object {
        $p = $_
        $start = $null; try { $start = Get-StartKey $p.StartTime } catch { }
        $cpu = $null; try { $cpu = $p.TotalProcessorTime.TotalSeconds } catch { }
        $parent = $null; if ($p.PSObject.Properties['Parent'] -and (Test-ProcessName $p.ProcessName) -eq $false) { try { $parent = $p.Parent.Id } catch { } }
        [pscustomobject]@{ Id = $p.Id; ParentId = $parent; Name = $p.ProcessName; Start = $start; Cpu = $cpu
            Ws = $p.WorkingSet64 / 1MB; Private = $p.PrivateMemorySize64 / 1MB; Peak = $p.PeakWorkingSet64 / 1MB
            Threads = $p.Threads.Count; Read = $null; Write = $null; Faults = $null }
    })
}

# Handles of the processes being followed: while a handle is open, the final CPU time of an exited process
# can still be read.
$handles = @{}
$names = @{}        # read while the process runs: not readable afterwards
$tracked = @{}
function Add-Handle($id) {
    try {
        $p = [System.Diagnostics.Process]::GetProcessById($id)
        $null = $p.Handle
        $key = "$($p.Id)|$(Get-StartKey $p.StartTime)"
        if (-not $handles.ContainsKey($key)) { $handles[$key] = $p; $tracked[$key] = $true; $names[$key] = $p.ProcessName }
    } catch { }
}
# Between two samples: notice new PowerFactory processes, so that short-lived workers are not lost.
function Find-NewWorkers {
    foreach ($p in @(Get-Process -Name $ProcessName -ErrorAction SilentlyContinue)) { Add-Handle $p.Id }
}

# ---- system inventory -------------------------------------------------------
function Get-SystemInventory {
    $s = [ordered]@{ label = $Label; computer_logical = [Environment]::ProcessorCount; powershell = $PSVersionTable.PSVersion.ToString()
        interval_s = $IntervalSeconds; poll_ms = $PollMilliseconds; notes = @() }
    if ($onWindows) {
        $s.cpu = @(Read-Safe 'CPU' { Get-Cim Win32_Processor | Select-Object Name, Manufacturer, NumberOfCores, NumberOfLogicalProcessors, MaxClockSpeed, CurrentClockSpeed, L2CacheSize, L3CacheSize, SocketDesignation })
        $s.computer = Read-Safe 'computer' { Get-Cim Win32_ComputerSystem | Select-Object Manufacturer, Model, HypervisorPresent, NumberOfProcessors, NumberOfLogicalProcessors, TotalPhysicalMemory, AutomaticManagedPagefile }
        $s.memory_modules = @(Read-Safe 'memory modules' { Get-Cim Win32_PhysicalMemory | Select-Object Capacity, Speed, ConfiguredClockSpeed, DeviceLocator, BankLabel })
        $s.numa_nodes = @(Read-Safe 'NUMA' { Get-Cim Win32_PerfFormattedData_PerfOS_NUMANodeMemory | Where-Object Name -ne '_Total' | Select-Object Name, TotalMBytes, AvailableMBytes })
        $s.pagefile = @(Read-Safe 'page file' { Get-Cim Win32_PageFileUsage | Select-Object Name, AllocatedBaseSize, CurrentUsage, PeakUsage })
        $s.disks = @(Read-Safe 'disks' { Get-PhysicalDisk | Select-Object FriendlyName, @{n='MediaType';e={"$($_.MediaType)"}}, @{n='BusType';e={"$($_.BusType)"}}, Size })
        $s.os = Read-Safe 'operating system' { Get-Cim Win32_OperatingSystem | Select-Object Caption, Version, BuildNumber }
        $s.power_plan = Read-Safe 'power plan' { (powercfg /getactivescheme | Out-String).Trim() }
    }
    $s.powerfactory = @(Get-Process -Name $ProcessName -ErrorAction SilentlyContinue | ForEach-Object {
        $p = $_
        [ordered]@{ name = $p.ProcessName; id = $p.Id
            version = (Read-Safe 'PowerFactory version' { $p.MainModule.FileVersionInfo.ProductVersion })
            affinity = (Read-Safe 'affinity' { [int64]$p.ProcessorAffinity }) }
    })
    if ($s.computer -and $s.computer.HypervisorPresent) {
        $s.notes += 'A hypervisor is present (also true on a physical PC with Hyper-V or virtualisation-based security).'
        $s.notes += 'Inside a VM these are not reliable: cores and sockets (virtual), cache sizes, clock speed and frequency counters, memory speed, NUMA layout, disk media type, and the CPU time the hypervisor takes away.'
    }
    $s.notes += 'Memory bandwidth used by a running program cannot be read from Windows counters.'
    $s.notes += 'The number of populated memory channels cannot be determined reliably by software here.'
    $s.notes += 'Process I/O counts file, network, pipe and cached traffic. Only the PhysicalDisk counters describe the disk.'
    $s.notes += "A process that starts and ends between two polls ($PollMilliseconds ms) is not seen."
    $s
}
$inventory = Get-SystemInventory
[System.IO.File]::WriteAllText((Join-Path $run 'system.json'), ($inventory | ConvertTo-Json -Depth 5), $utf8)

$columns = 'epoch,t_s,dt_s,cpu_total,queue,ctx_s,avail_mb,total_mb,commit_mb,commit_limit_mb,pagefaults_s,pages_in_s,page_reads_s,disk_read_bps,disk_write_bps,disk_reads_s,disk_writes_s,disk_busy_pct,disk_read_ms,disk_write_ms,disk_queue,pf_processes,pf_cores,pf_cpu_delta_s,pf_busiest_thread_cores,pf_active_threads,pf_threads,pf_ws_mb,pf_private_mb,pf_peak_ws_mb,pf_io_read_bps,pf_io_write_bps,pf_pagefaults_s,sample_ms,monitor_cpu_delta_s'
New-Table 'samples.csv' $columns
New-Table 'cores.csv' 'epoch,cpu,util,mhz,performance_pct'
New-Table 'vm.csv' 'epoch,counter,value'
New-Table 'processes.csv' 'epoch,pid,parent_pid,name,start_s,cpu_s,affinity_mask,processors,ws_mb,private_mb,exited'
[System.IO.File]::WriteAllText((Join-Path $run 'markers.csv'), "epoch,event,label,source`r`n", $utf8)

$vmClasses = @()
if ($onWindows) { $vmClasses = @(Read-Safe 'VMware guest counters' { Get-CimClass -ClassName 'Win32_PerfRawData_vmGuestLib*' | ForEach-Object { $_.CimClassName } }) }
$totalMb = $null
if ($inventory.computer) { $totalMb = [double]($inventory.computer.TotalPhysicalMemory / 1MB) }

$previous = @{ t = $null; ticks = $null; cpu = @{}; thread = @{}; io = @{}; disk = $null; self = $null }
$self = [System.Diagnostics.Process]::GetCurrentProcess()
[System.IO.File]::WriteAllText((Join-Path $OutputRoot 'current.txt'), $run, $utf8)
Write-Host "Recording into $run (every $IntervalSeconds s)"
Write-Host 'B = calculation begins, E = calculation ends, Q = quit'
$watch = [System.Diagnostics.Stopwatch]::StartNew()
$next = 0.0
$quit = $false
try {
    while (-not $quit) {
        $sample = [System.Diagnostics.Stopwatch]::StartNew()
        $t = $watch.Elapsed.TotalSeconds          # monotonic: not affected by clock changes
        $now = Get-Epoch
        $ticks = Get-StartKey ([DateTime]::UtcNow)
        $dt = $null; if ($null -ne $previous.t) { $dt = $t - $previous.t }
        $row = @{ epoch = $now; t_s = $t; dt_s = $dt }
        if ($onWindows) {
            $system = Read-Safe 'system counters' { Get-Cim Win32_PerfFormattedData_PerfOS_System $null @('ProcessorQueueLength', 'ContextSwitchesPersec') }
            if ($system) { $row.queue = $system.ProcessorQueueLength; $row.ctx_s = $system.ContextSwitchesPersec }
            $memory = Read-Safe 'memory counters' { Get-Cim Win32_PerfFormattedData_PerfOS_Memory $null @('AvailableBytes', 'CommittedBytes', 'CommitLimit', 'PageFaultsPersec', 'PagesInputPersec', 'PageReadsPersec') }
            if ($memory) {
                $row.avail_mb = [double]($memory.AvailableBytes / 1MB); $row.total_mb = $totalMb
                $row.commit_mb = [double]($memory.CommittedBytes / 1MB); $row.commit_limit_mb = [double]($memory.CommitLimit / 1MB)
                $row.pagefaults_s = $memory.PageFaultsPersec; $row.pages_in_s = $memory.PagesInputPersec; $row.page_reads_s = $memory.PageReadsPersec
            }
            foreach ($core in @(Read-Safe 'processor counters' { Get-Cim Win32_PerfFormattedData_Counters_ProcessorInformation $null @('Name', 'PercentProcessorTime', 'ProcessorFrequency', 'PercentProcessorPerformance') })) {
                if (-not $core) { continue }
                if ($core.Name -eq '_Total') { $row.cpu_total = $core.PercentProcessorTime }
                elseif ($core.Name -notlike '*_Total') { Add-Row 'cores.csv' @($now, ($core.Name -replace ',', ':'), $core.PercentProcessorTime, $core.ProcessorFrequency, $core.PercentProcessorPerformance) }
            }
            $disks = @(Read-Safe 'disk counters' { Get-Cim Win32_PerfFormattedData_PerfDisk_PhysicalDisk })
            $total = $disks | Where-Object Name -eq '_Total'
            if ($total) {
                $row.disk_read_bps = $total.DiskReadBytesPersec; $row.disk_write_bps = $total.DiskWriteBytesPersec
                $row.disk_reads_s = $total.DiskReadsPersec; $row.disk_writes_s = $total.DiskWritesPersec; $row.disk_queue = $total.CurrentDiskQueueLength
                $row.disk_busy_pct = ($disks | Where-Object Name -ne '_Total' | ForEach-Object { [math]::Max(0, 100 - [double]$_.PercentIdleTime) } | Measure-Object -Maximum).Maximum
            }
            # Latency from the raw counters: the formatted ones are whole seconds and therefore useless.
            $raw = Read-Safe 'disk latency' { Get-Cim Win32_PerfRawData_PerfDisk_PhysicalDisk "Name='_Total'" }
            if ($raw -and $previous.disk) {
                foreach ($kind in 'Read', 'Write') {
                    $operations = [double]$raw."AvgDisksecPer${kind}_Base" - [double]$previous.disk."AvgDisksecPer${kind}_Base"
                    if ($operations -gt 0) {
                        $row."disk_$($kind.ToLower())_ms" = 1000.0 * (([double]$raw."AvgDisksecPer$kind" - [double]$previous.disk."AvgDisksecPer$kind") / [double]$raw.Frequency_PerfTime) / $operations
                    }
                }
            }
            $previous.disk = $raw
            foreach ($class in $vmClasses) {
                foreach ($instance in @(Read-Safe $class { Get-Cim $class })) {
                    if (-not $instance) { continue }
                    foreach ($property in $instance.CimInstanceProperties) {
                        if ($property.Value -is [ValueType]) { Add-Row 'vm.csv' @($now, "$class.$($property.Name)", $property.Value) }
                    }
                }
            }
        }

        # ---- PowerFactory processes ----
        $table = @(Get-ProcessTable)
        $byId = @{}; foreach ($p in $table) { $byId[$p.Id] = $p }
        $ids = @(Get-RelatedIds $table $tracked)
        foreach ($id in $ids) { Add-Handle $id }
        $cpuNow = @{}; $starts = @{}; $exited = @{}; $processors = @{}; $masks = @{}
        foreach ($key in @($handles.Keys)) {
            $p = $handles[$key]
            $starts[$key] = [long]($key.Split('|')[1])
            try { $exited[$key] = $p.HasExited } catch { $exited[$key] = $false }
            try { $cpuNow[$key] = $p.TotalProcessorTime.TotalSeconds } catch { $cpuNow[$key] = $null }
            if (-not $exited[$key]) {
                try { $mask = [int64]$p.ProcessorAffinity; if ($mask -ne 0) { $masks[$key] = $mask; $processors[$key] = [Convert]::ToString($mask, 2).Replace('0', '').Length } } catch { }
            }
        }
        # A process whose handle cannot be opened still counts with the value of the process table.
        foreach ($id in $ids) {
            $p = $byId[$id]; $key = "$($p.Id)|$($p.Start)"
            if (-not $cpuNow.ContainsKey($key) -and -not $handles.ContainsKey($key)) { $cpuNow[$key] = $p.Cpu; $starts[$key] = $p.Start; $tracked[$key] = $true }
        }
        $delta = Get-CpuDelta $previous.cpu $cpuNow $starts $previous.ticks
        $row.pf_processes = $ids.Count
        if ($null -ne $delta -and $dt -and $cpuNow.Count) { $row.pf_cpu_delta_s = $delta; $row.pf_cores = $delta / $dt }

        $threadNow = @{}; $busiest = $null; $active = 0
        $ws = $null; $private = $null; $peak = $null; $threadCount = $null; $read = $null; $write = $null; $faults = $null
        foreach ($id in $ids) {
            $p = $byId[$id]; $key = "$($p.Id)|$($p.Start)"
            Add-Row 'processes.csv' @($now, $p.Id, $p.ParentId, $p.Name, $p.Start, $cpuNow[$key], $masks[$key], $processors[$key], $p.Ws, $p.Private, 0)
            $ws += $p.Ws; $private += $p.Private; $peak += $p.Peak; $threadCount += $p.Threads
            if ($dt -and $previous.io.ContainsKey($key) -and $null -ne $p.Read) {
                $before = $previous.io[$key]
                $read += ($p.Read - $before.Read) / $dt; $write += ($p.Write - $before.Write) / $dt; $faults += ($p.Faults - $before.Faults) / $dt
            }
            $previous.io[$key] = $p
            # Per thread: shows a single-thread limit even when Windows moves the thread between processors.
            if ($handles.ContainsKey($key) -and -not $exited[$key]) {
                $threadList = @(); try { $handles[$key].Refresh(); $threadList = @($handles[$key].Threads) } catch { }
                foreach ($thread in $threadList) {
                    try { $used = $thread.TotalProcessorTime.TotalSeconds } catch { continue }
                    $threadKey = "$key/$($thread.Id)"; $threadNow[$threadKey] = $used
                    if ($dt -and $previous.thread.ContainsKey($threadKey)) {
                        $cores = ($used - $previous.thread[$threadKey]) / $dt
                        # One thread cannot use more than one processor: then the id belongs to another thread now.
                        if ($cores -lt 0 -or $cores -gt 1.1) { continue }
                        if ($null -eq $busiest -or $cores -gt $busiest) { $busiest = $cores }
                        if ($cores -gt 0.1) { $active++ }
                    }
                }
            }
        }
        $previous.thread = $threadNow
        $row.pf_ws_mb = $ws; $row.pf_private_mb = $private; $row.pf_peak_ws_mb = $peak; $row.pf_threads = $threadCount
        $row.pf_io_read_bps = $read; $row.pf_io_write_bps = $write; $row.pf_pagefaults_s = $faults
        if ($null -ne $busiest) { $row.pf_busiest_thread_cores = $busiest; $row.pf_active_threads = $active }
        # Exited processes: their last CPU time is now counted; forget them.
        foreach ($key in @($handles.Keys)) {
            if ($exited[$key]) {
                Add-Row 'processes.csv' @($now, $key.Split('|')[0], $null, $names[$key], $key.Split('|')[1], $cpuNow[$key], $null, $null, $null, $null, 1)
                $handles[$key].Dispose(); $handles.Remove($key); $names.Remove($key); $tracked.Remove($key); $cpuNow.Remove($key)
            }
        }
        $previous.cpu = $cpuNow; $previous.t = $t; $previous.ticks = $ticks

        $self.Refresh(); $own = $self.TotalProcessorTime.TotalSeconds
        if ($null -ne $previous.self) { $row.monitor_cpu_delta_s = $own - $previous.self }
        $previous.self = $own
        $row.sample_ms = $sample.Elapsed.TotalMilliseconds
        Add-Row 'samples.csv' @($columns.Split(',') | ForEach-Object { $row[$_] })
        foreach ($writer in $writers.Values) { $writer.Flush() }
        [System.IO.File]::WriteAllText((Join-Path $run 'heartbeat.txt'), (Format-Value $now), $utf8)
        if ($DurationSeconds -ne 0 -and $watch.Elapsed.TotalSeconds -ge $DurationSeconds) { break }

        $next += $IntervalSeconds
        if ($next -lt $watch.Elapsed.TotalSeconds) { $next = $watch.Elapsed.TotalSeconds + $IntervalSeconds }
        $polled = [System.Diagnostics.Stopwatch]::StartNew()
        while (-not $quit -and $watch.Elapsed.TotalSeconds -lt $next) {
            try {
                while ([Console]::KeyAvailable) {
                    switch ([Console]::ReadKey($true).Key) {
                        'B' { Add-Marker 'begin' $Calculation; Write-Host 'Marker: begin' }
                        'E' { Add-Marker 'end' $Calculation; Write-Host 'Marker: end' }
                        'Q' { $quit = $true }
                    }
                }
            } catch { }   # no console (ISE, redirected): use pf_benchmark.py for markers
            if ($polled.ElapsedMilliseconds -ge $PollMilliseconds) { Find-NewWorkers; $polled.Restart() }
            Start-Sleep -Milliseconds ([int][math]::Max(1, [math]::Min(100, 1000 * ($next - $watch.Elapsed.TotalSeconds))))
        }
    }
}
finally {
    foreach ($writer in $writers.Values) { $writer.Dispose() }
    foreach ($p in $handles.Values) { $p.Dispose() }
    Remove-Item (Join-Path $run 'heartbeat.txt') -ErrorAction SilentlyContinue
    Write-Host "Stopped. Report:  python perf_report.py `"$run`""
}
