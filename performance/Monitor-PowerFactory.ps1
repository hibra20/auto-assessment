<#
Records system load and the load of ONE PowerFactory instance while you calculate (passive monitoring).
Reads only. No administrator rights. Nothing is sent anywhere. policy.json next to this file is required.

  .\Monitor-PowerFactory.ps1 -Label vm8                            # the only PowerFactory of the current user
  .\Monitor-PowerFactory.ps1 -Label vm8 -PowerFactoryPid 1234      # when several are open
  Keys while running:  B = calculation begins, E = calculation ends, Q = quit (Ctrl+C works too).

Recorded processes: the selected instance and its descendants that belong to the current user. No paths,
command lines, user names or project names are recorded. An empty field means "not measured".

Keep this file pure ASCII: Windows PowerShell 5.1 reads a file without byte order mark as ANSI.
#>
[CmdletBinding()]
param(
    [ValidatePattern('^[A-Za-z0-9_-]{1,32}$')][string]$Label = 'run',     # do not use project or grid names
    [ValidateRange(1, 60)][int]$IntervalSeconds = 5,
    [ValidateRange(100, 5000)][int]$PollMilliseconds = 500,
    [ValidateRange(0, 2147483647)][int]$PowerFactoryPid = 0,
    [ValidatePattern('^[A-Za-z0-9_]+\*?$')][string]$ImageName = 'PowerFactory*',
    [ValidateSet('manual', 'ldf', 'shc', 'n1', 'qds', 'sim', 'opf')][string]$Calculation = 'manual',
    [string]$OutputFolder = '',          # must lie inside an approved folder of policy.json; empty: the first one
    [ValidateRange(0, 604800)][int]$DurationSeconds = 0,
    [switch]$DefineOnly                  # only define the functions (used by the tests)
)
$ErrorActionPreference = 'Stop'
if ($ExecutionContext.SessionState.LanguageMode -ne 'FullLanguage') {
    Write-Error 'PowerShell runs in Constrained Language Mode (application control). The monitor does not run like this; ask IT to approve the signed script.' -ErrorAction Continue
    exit 2
}
$inv = [System.Globalization.CultureInfo]::InvariantCulture
$utf8 = New-Object System.Text.UTF8Encoding($false)
$onWindows = [Environment]::OSVersion.Platform -eq 'Win32NT'
$warned = @{}
$version = '3.0'
$logSource = 'monitor'

# ---- policy and paths (the same rules as in pf_benchmark.py) ------------------
$policyKeys = 'version', 'approved_output_roots', 'approved_test_projects', 'allowed_calculations', 'allow_affinity',
    'allow_disk_test', 'max_threads', 'reserved_processors', 'max_memory_mb', 'min_free_memory_mb', 'min_free_disk_mb',
    'max_benchmark_minutes', 'max_pf_benchmark_minutes', 'max_monitor_hours', 'max_output_mb'
function Read-Policy($file) {
    try { $policy = [System.IO.File]::ReadAllText($file) | ConvertFrom-Json } catch { throw "policy.json cannot be read." }
    $found = @($policy.PSObject.Properties | ForEach-Object { $_.Name })
    if (@(Compare-Object $found $policyKeys).Count) { throw 'policy.json has missing or unknown entries.' }
    foreach ($key in $policyKeys) {
        $value = $policy.$key
        if ($key -like 'allow_*') { if ($value -isnot [bool]) { throw "policy.json: $key must be true or false." } }
        elseif ($key -like 'approved_*' -or $key -eq 'allowed_calculations') { if ($value -isnot [array]) { throw "policy.json: $key must be a list of texts." }; foreach ($item in @($value)) { if ($null -ne $item -and $item -isnot [string]) { throw "policy.json: $key must be a list of texts." } } }
        elseif (($value -isnot [int] -and $value -isnot [long]) -or $value -lt 0) { throw "policy.json: $key must be a number of at least 0." }
    }
    if ($policy.version -ne 1 -or -not @($policy.approved_output_roots).Count) { throw 'policy.json: version 1 with an approved output folder is required.' }
    $policy
}
function Resolve-CheckedPath([string]$text) {
    if (-not $text -or $text.StartsWith('\\') -or $text.StartsWith('//') -or $text.Contains('%')) { throw 'Network, device and unexpanded paths are not allowed.' }
    if (-not [System.IO.Path]::IsPathRooted($text) -or ($text -split '[\\/]') -contains '..') { throw 'Only absolute paths without ".." are allowed.' }
    $full = [System.IO.Path]::GetFullPath($text).TrimEnd('\', '/')
    if ($onWindows) {
        if ($full -notmatch '^[A-Za-z]:(\\|$)' -or $full.Substring(2).Contains(':')) { throw 'Only local drive letters without streams are allowed.' }
        $drive = $full.Substring(0, 2)
        if ((New-Object System.IO.DriveInfo($drive)).DriveType -ne 'Fixed') { throw "The drive $drive is not a local fixed drive." }
        if (@(& (Join-Path $env:SystemRoot 'System32\subst.exe')) -match "^$drive") { throw "The drive $drive is a substituted drive." }
    }
    $part = $full
    while ($part) {
        $item = Get-Item -LiteralPath $part -Force -ErrorAction SilentlyContinue
        if ($item -and ($item.Attributes -band [System.IO.FileAttributes]::ReparsePoint)) { throw 'The path contains a link, junction or redirected folder.' }
        $part = [System.IO.Path]::GetDirectoryName($part)
    }
    $full
}
function Test-Inside([string]$path, [string]$root) {
    $comparison = [System.StringComparison]::Ordinal
    if ($onWindows) { $comparison = [System.StringComparison]::OrdinalIgnoreCase }
    $path.Equals($root, $comparison) -or $path.StartsWith($root + [System.IO.Path]::DirectorySeparatorChar, $comparison)
}
function Resolve-ApprovedPath([string]$text, $policy) {
    $path = Resolve-CheckedPath $text
    foreach ($root in @($policy.approved_output_roots)) {
        if (Test-Inside $path (Resolve-CheckedPath ([Environment]::ExpandEnvironmentVariables($root)))) { return $path }
    }
    throw 'The path is outside the approved folders of policy.json.'
}
# Only the current user, SYSTEM and administrators may access the folder.
function Protect-Folder([string]$path) {
    if ($onWindows) {
        $user = [System.Security.Principal.WindowsIdentity]::GetCurrent().User.Value
        $null = & (Join-Path $env:SystemRoot 'System32\icacls.exe') $path /inheritance:r /grant:r "*${user}:(OI)(CI)F" '*S-1-5-18:(OI)(CI)F' '*S-1-5-32-544:(OI)(CI)F'
    } else { $null = & /bin/chmod 700 $path }
    if ($LASTEXITCODE -ne 0) { throw 'Access rights of the output folder cannot be restricted.' }
}
function Get-ApprovedFolder([string]$text, $policy) {
    $path = Resolve-ApprovedPath $text $policy
    if (-not (Test-Path -LiteralPath $path)) { $null = New-Item -ItemType Directory -Path $path; Protect-Folder $path }
    Resolve-ApprovedPath $path $policy
}
# Text that a spreadsheet would take as a formula gets a leading apostrophe; numbers stay numbers.
function Format-Value($v) {
    if ($null -eq $v) { return '' }
    if ($v -is [double] -or $v -is [single] -or $v -is [decimal]) { return ([double]$v).ToString('0.####', $inv) }
    if ($v -is [ValueType]) { return [string]$v }
    $text = [string]$v
    if ($text.Length -and '=+-@'.IndexOf($text[0]) -ge 0 -or $text.StartsWith("`t") -or $text.StartsWith("`r")) { $text = "'" + $text }
    if ($text.IndexOfAny([char[]]",`"`r`n") -ge 0) { $text = '"' + $text.Replace('"', '""') + '"' }
    $text
}
# Files that are written again must not be links to something else.
function Assert-PlainFile([string]$file) {
    $item = Get-Item -LiteralPath $file -Force -ErrorAction SilentlyContinue
    if ($item -and ($item.Attributes -band [System.IO.FileAttributes]::ReparsePoint)) { throw 'A status or log file of the output folder is a link.' }
}
function Write-SecurityLog($root, $event_, $detail) {
    $file = Join-Path $root 'security.log'
    Assert-PlainFile $file
    $detail = "$detail".Replace($root, '<folder>')       # no paths (they contain the user name)
    if (-not (Test-Path -LiteralPath $file)) { [System.IO.File]::WriteAllText($file, "time,script,event,detail`r`n", $utf8) }
    [System.IO.File]::AppendAllText($file, ((@((Get-Date -Format 's'), "$logSource $version", $event_, $detail) | ForEach-Object { Format-Value $_ }) -join ',') + "`r`n", $utf8)
}

# ---- processes ----------------------------------------------------------------
# A source that is missing or denied is reported once and leaves its columns empty.
function Read-Safe($name, [scriptblock]$query) {
    try { & $query } catch {
        if (-not $warned.ContainsKey($name)) { $warned[$name] = $true; Write-Warning "$name not available: $($_.Exception.Message)" }
    }
}
# Start of a process in whole seconds. WMI cuts the start time to microseconds, .NET does not: both must give
# the same key, or one process is counted twice.
function Get-StartKey([datetime]$start) { [long][math]::Floor($start.ToUniversalTime().Ticks / 10000000) }

$owners = @{}
function Get-CurrentUserId {
    if ($onWindows) { [System.Security.Principal.WindowsIdentity]::GetCurrent().User.Value } else { (& /usr/bin/id -u).Trim() }
}
# Owner of a process; $null when it cannot be determined (then it is not ours).
function Get-OwnerId($process) {
    $key = "$($process.Id)|$($process.Start)"
    if (-not $owners.ContainsKey($key)) {
        $owner = $null
        try {
            if ($onWindows) {
                $item = Get-CimInstance Win32_Process -Filter "ProcessId=$([int]$process.Id)"
                $answer = Invoke-CimMethod -InputObject $item -MethodName GetOwnerSid
                if ($answer.ReturnValue -eq 0) { $owner = $answer.Sid }
            } else { $owner = (& /bin/ps -o uid= -p ([int]$process.Id)).Trim() }
        } catch { }
        $owners[$key] = $owner
    }
    $owners[$key]
}
# The PowerFactory instance to watch. Exactly one of the current user, or the one named by -PowerFactoryPid.
function Select-Instance($table, [int]$requested, [string]$pattern, [string]$me) {
    $mine = @($table | Where-Object { ($_.Name -replace '\.exe$', '') -like $pattern -and (Get-OwnerId $_) -eq $me })
    if ($requested) { $mine = @($mine | Where-Object { $_.Id -eq $requested }) }
    if (-not $mine.Count) { throw "No matching PowerFactory of the current user is running$(if ($requested) { " with id $requested" })." }
    if ($mine.Count -gt 1) { throw "Several instances are running (ids $(($mine | ForEach-Object { $_.Id }) -join ', ')). Choose one with -PowerFactoryPid." }
    $mine[0]
}
# The instance, its descendants at any depth and processes followed before; only those of the current user.
# Returns @() when the instance itself has ended.
function Get-FamilyIds($table, [string]$instanceKey, $tracked, [string]$me) {
    $byId = @{}; foreach ($p in $table) { $byId[$p.Id] = $p }
    $family = @{}
    foreach ($p in $table) {
        $key = "$($p.Id)|$($p.Start)"
        if ($key -eq $instanceKey -or ($tracked.ContainsKey($key) -and (Get-OwnerId $p) -eq $me)) { $family[$p.Id] = $true }
    }
    if (-not @($table | Where-Object { "$($_.Id)|$($_.Start)" -eq $instanceKey }).Count) { return @() }
    do {
        $grew = $false
        foreach ($p in $table) {
            if ($family.ContainsKey($p.Id) -or $null -eq $p.ParentId -or -not $family.ContainsKey($p.ParentId)) { continue }
            # A parent id that was given to a newer process is not the parent.
            $parent = $byId[$p.ParentId]
            if ($null -eq $parent.Start -or $null -eq $p.Start -or $parent.Start -gt $p.Start) { continue }
            if ((Get-OwnerId $p) -ne $me) { continue }
            $family[$p.Id] = $true; $grew = $true
        }
    } while ($grew)
    @($family.Keys)
}
# CPU seconds used since the last call. $state: "id|start" -> CPU seconds at that time; $current: the same for the
# processes now (for an exited process its final value). A process that is new and started inside the interval
# counts completely; one that was already running when first seen counts from now on. Returns $null without history.
function Get-CpuDelta($state, $current, $starts, $intervalStart) {
    $delta = 0.0
    foreach ($key in $current.Keys) {
        $now = $current[$key]
        if ($null -eq $now) { continue }
        if ($state.ContainsKey($key)) { $delta += [math]::Max(0.0, $now - $state[$key]) }
        elseif ($null -ne $intervalStart -and $null -ne $starts[$key] -and $starts[$key] -ge $intervalStart) { $delta += $now }
    }
    if ($null -eq $intervalStart) { return $null }
    $delta
}
if ($DefineOnly) { return }

# One query gives parents, CPU time, memory and I/O of all processes. Only the family is ever written.
function Get-ProcessTable {
    if ($onWindows) {
        $rows = Get-CimInstance Win32_Process -Property ProcessId, ParentProcessId, Name, CreationDate, KernelModeTime, UserModeTime, WorkingSetSize, PrivatePageCount, PeakWorkingSetSize, ThreadCount, ReadTransferCount, WriteTransferCount, PageFaults
        return @($rows | ForEach-Object {
            $start = $null; if ($_.CreationDate) { $start = Get-StartKey $_.CreationDate }
            [pscustomobject]@{ Id = [int]$_.ProcessId; ParentId = [int]$_.ParentProcessId; Name = $_.Name; Start = $start
                Cpu = ([double]$_.KernelModeTime + [double]$_.UserModeTime) / 1e7
                Ws = [double]$_.WorkingSetSize / 1MB; Private = [double]$_.PrivatePageCount / 1MB
                Peak = [double]$_.PeakWorkingSetSize / 1KB; Threads = [int]$_.ThreadCount
                Read = [double]$_.ReadTransferCount; Write = [double]$_.WriteTransferCount; Faults = [double]$_.PageFaults }
        })
    }
    @(Get-Process | ForEach-Object {
        $p = $_
        $start = $null; try { $start = Get-StartKey $p.StartTime } catch { }
        $cpu = $null; try { $cpu = $p.TotalProcessorTime.TotalSeconds } catch { }
        $parent = $null; try { $parent = $p.Parent.Id } catch { }
        [pscustomobject]@{ Id = $p.Id; ParentId = $parent; Name = $p.ProcessName; Start = $start; Cpu = $cpu
            Ws = $p.WorkingSet64 / 1MB; Private = $p.PrivateMemorySize64 / 1MB; Peak = $p.PeakWorkingSet64 / 1MB
            Threads = $p.Threads.Count; Read = $null; Write = $null; Faults = $null }
    })
}

$logRoot = $null
try {
    $policy = Read-Policy (Join-Path $PSScriptRoot 'policy.json')
    $first = [Environment]::ExpandEnvironmentVariables(@($policy.approved_output_roots)[0])
    if (-not $OutputFolder) { $OutputFolder = $first }
    $OutputFolder = Get-ApprovedFolder $OutputFolder $policy
    $logRoot = $OutputFolder
    $me = Get-CurrentUserId
    $instance = Select-Instance @(Get-ProcessTable) $PowerFactoryPid $ImageName $me
} catch {
    if ($logRoot) { Write-SecurityLog $logRoot 'refused' $_.Exception.Message }
    Write-Error "Not started: $($_.Exception.Message)" -ErrorAction Continue
    exit 2
}
$instanceKey = "$($instance.Id)|$($instance.Start)"

# A new folder for every recording; nothing existing is overwritten.
$run = Join-Path $OutputFolder ('{0}_{1}_{2}' -f (Get-Date -Format 'yyyyMMdd-HHmmss'), [guid]::NewGuid().ToString('N').Substring(0, 6), $Label)
$null = New-Item -ItemType Directory -Path $run
Protect-Folder $run
$writers = @{}
function New-Table($name, $header) {
    $stream = New-Object System.IO.FileStream((Join-Path $run $name), [System.IO.FileMode]::CreateNew, [System.IO.FileAccess]::Write, [System.IO.FileShare]::Read)
    $writers[$name] = New-Object System.IO.StreamWriter($stream, $utf8, 65536)
    $writers[$name].WriteLine($header)
}
function Add-Row($name, $values) { $writers[$name].WriteLine((($values | ForEach-Object { Format-Value $_ }) -join ',')) }
function Get-Epoch { [DateTimeOffset]::UtcNow.ToUnixTimeMilliseconds() / 1000.0 }
# markers.csv is also written by pf_benchmark.py, so it is never held open here.
function Add-Marker($event_) {
    [System.IO.File]::AppendAllText((Join-Path $run 'markers.csv'), ('{0},{1},{2},key' -f (Format-Value (Get-Epoch)), $event_, $Calculation) + "`r`n", $utf8)
}
function Get-Cim($class, $filter, $properties) {
    $arguments = @{ ClassName = $class }
    if ($filter) { $arguments.Filter = $filter }
    if ($properties) { $arguments.Property = $properties }
    Get-CimInstance @arguments
}

# Handles of the followed processes: while a handle is open, the final CPU time of an exited process is readable.
$handles = @{}; $names = @{}; $tracked = @{}
function Add-Handle($id, $start) {
    try {
        $p = [System.Diagnostics.Process]::GetProcessById($id)
        $null = $p.Handle
        $key = "$($p.Id)|$(Get-StartKey $p.StartTime)"
        if ($key -ne "$id|$start" -or $handles.ContainsKey($key)) { $p.Dispose(); return }
        $handles[$key] = $p; $tracked[$key] = $true; $names[$key] = $p.ProcessName
    } catch { }
}
# Between two samples: new children of the followed processes, so that short-lived workers are not lost.
$seen = @{}
function Find-NewWorkers {
    foreach ($p in @(Get-Process)) {
        if ($seen.ContainsKey($p.Id)) { continue }
        $seen[$p.Id] = $true
        try {
            $parent = $null
            if ($onWindows) { $parent = (Get-CimInstance Win32_Process -Filter "ProcessId=$($p.Id)" -Property ParentProcessId).ParentProcessId } else { $parent = $p.Parent.Id }
            $item = [pscustomobject]@{ Id = $p.Id; Start = (Get-StartKey $p.StartTime) }
            # The parent must be followed and must not be younger than the child (reused id).
            if (-not @($tracked.Keys | Where-Object { $_.Split('|')[0] -eq [string]$parent -and [long]$_.Split('|')[1] -le $item.Start }).Count) { continue }
            if ((Get-OwnerId $item) -eq $me) { Add-Handle $item.Id $item.Start }
        } catch { }
    }
}

# ---- system inventory: what the analysis needs, without names, paths and serial numbers ----
function Get-SystemInventory {
    $s = [ordered]@{ label = $Label; script_version = $version; computer_logical = [Environment]::ProcessorCount
        powershell = $PSVersionTable.PSVersion.ToString(); interval_s = $IntervalSeconds; poll_ms = $PollMilliseconds; notes = @() }
    if ($onWindows) {
        $s.cpu = @(Read-Safe 'CPU' { Get-Cim Win32_Processor | Select-Object Name, NumberOfCores, NumberOfLogicalProcessors, MaxClockSpeed, L2CacheSize, L3CacheSize })
        $s.computer = Read-Safe 'computer' { Get-Cim Win32_ComputerSystem | Select-Object Manufacturer, Model, HypervisorPresent, NumberOfProcessors, NumberOfLogicalProcessors, TotalPhysicalMemory }
        $s.memory_modules = @(Read-Safe 'memory modules' { Get-Cim Win32_PhysicalMemory | Select-Object Capacity, ConfiguredClockSpeed })
        $s.numa_nodes = @(Read-Safe 'NUMA' { Get-Cim Win32_PerfFormattedData_PerfOS_NUMANodeMemory | Where-Object Name -ne '_Total' | Select-Object TotalMBytes })
        $s.pagefile = @(Read-Safe 'page file' { Get-Cim Win32_PageFileUsage | Select-Object AllocatedBaseSize, PeakUsage })
        $s.disks = @(Read-Safe 'disks' { Get-PhysicalDisk | Select-Object @{n='MediaType';e={"$($_.MediaType)"}}, @{n='BusType';e={"$($_.BusType)"}}, Size })
        $s.os = Read-Safe 'operating system' { Get-Cim Win32_OperatingSystem | Select-Object Caption, Version, BuildNumber }
        $s.power_plan = Read-Safe 'power plan' { ((& (Join-Path $env:SystemRoot 'System32\powercfg.exe') /getactivescheme) -join ' ') -replace '^[^(]*', '' }
    }
    $s.powerfactory = @([ordered]@{ version = (Read-Safe 'PowerFactory version' { [System.Diagnostics.Process]::GetProcessById($instance.Id).MainModule.FileVersionInfo.ProductVersion }) })
    if ($s.computer -and $s.computer.HypervisorPresent) {
        $s.notes += 'A hypervisor is present (also true on a physical PC with Hyper-V or virtualisation-based security).'
        $s.notes += 'Inside a VM these are not reliable: cores and sockets (virtual), cache sizes, clock speed and frequency counters, memory speed, NUMA layout, disk media type, and the CPU time the hypervisor takes away.'
    }
    $s.notes += 'Memory bandwidth used by a running program cannot be read from Windows counters.'
    $s.notes += 'Process I/O counts file, network, pipe and cached traffic. Only the PhysicalDisk counters describe the disk.'
    $s.notes += 'Recorded processes are the selected PowerFactory and its descendants. A worker started by a Windows service instead is not seen.'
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

$limitSeconds = 3600 * $policy.max_monitor_hours
if ($DurationSeconds -and $DurationSeconds -lt $limitSeconds) { $limitSeconds = $DurationSeconds }
$previous = @{ t = $null; ticks = $null; cpu = @{}; thread = @{}; io = @{}; disk = $null; self = $null }
$self = [System.Diagnostics.Process]::GetCurrentProcess()
Assert-PlainFile (Join-Path $OutputFolder 'current.txt')
[System.IO.File]::WriteAllText((Join-Path $OutputFolder 'current.txt'), $run, $utf8)
Write-SecurityLog $OutputFolder 'monitoring started' ('pid {0}, folder {1}' -f $instance.Id, (Split-Path $run -Leaf))
Write-Host "Recording PowerFactory process $($instance.Id) into $run (every $IntervalSeconds s)"
Write-Host 'B = calculation begins, E = calculation ends, Q = quit'
$watch = [System.Diagnostics.Stopwatch]::StartNew()
$next = 0.0
$quit = $false
$reason = 'stopped by the user'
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
                foreach ($instanceRow in @(Read-Safe $class { Get-Cim $class })) {
                    if (-not $instanceRow) { continue }
                    foreach ($property in $instanceRow.CimInstanceProperties) {
                        if ($property.Value -is [ValueType]) { Add-Row 'vm.csv' @($now, "$class.$($property.Name)", $property.Value) }
                    }
                }
            }
        }

        # ---- the selected PowerFactory and its workers ----
        $table = @(Get-ProcessTable)
        $byId = @{}; foreach ($p in $table) { $byId[$p.Id] = $p; $seen[$p.Id] = $true }
        $ids = @(Get-FamilyIds $table $instanceKey $tracked $me)
        if (-not $ids.Count) { $reason = 'the selected PowerFactory has ended'; break }
        foreach ($id in $ids) { $tracked["$id|$($byId[$id].Start)"] = $true; Add-Handle $id $byId[$id].Start }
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
            if (-not $cpuNow.ContainsKey($key) -and -not $handles.ContainsKey($key)) { $cpuNow[$key] = $p.Cpu; $starts[$key] = $p.Start }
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
                Add-Row 'processes.csv' @($now, [int]$key.Split('|')[0], $null, $names[$key], [long]$key.Split('|')[1], $cpuNow[$key], $null, $null, $null, $null, 1)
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

        # Limits of the recording itself.
        if ($watch.Elapsed.TotalSeconds -ge $limitSeconds) { $reason = 'duration limit reached'; break }
        $size = (Get-ChildItem -LiteralPath $run -File | Measure-Object -Property Length -Sum).Sum
        if ($size -gt 1MB * $policy.max_output_mb) { $reason = 'output size limit reached'; break }
        if ((New-Object System.IO.DriveInfo([System.IO.Path]::GetPathRoot($run))).AvailableFreeSpace -lt 1MB * $policy.min_free_disk_mb) { $reason = 'free disk space below the limit'; break }

        $next += $IntervalSeconds
        if ($next -lt $watch.Elapsed.TotalSeconds) { $next = $watch.Elapsed.TotalSeconds + $IntervalSeconds }
        $polled = [System.Diagnostics.Stopwatch]::StartNew()
        while (-not $quit -and $watch.Elapsed.TotalSeconds -lt $next) {
            try {
                while ([Console]::KeyAvailable) {
                    switch ([Console]::ReadKey($true).Key) {
                        'B' { Add-Marker 'begin'; Write-Host 'Marker: begin' }
                        'E' { Add-Marker 'end'; Write-Host 'Marker: end' }
                        'Q' { $quit = $true }
                    }
                }
            } catch { }   # no console (ISE, redirected)
            if ($polled.ElapsedMilliseconds -ge $PollMilliseconds) { Find-NewWorkers; $polled.Restart() }
            Start-Sleep -Milliseconds ([int][math]::Max(1, [math]::Min(100, 1000 * ($next - $watch.Elapsed.TotalSeconds))))
        }
    }
}
finally {
    foreach ($writer in $writers.Values) { $writer.Dispose() }
    foreach ($p in $handles.Values) { $p.Dispose() }
    Remove-Item -LiteralPath (Join-Path $run 'heartbeat.txt') -ErrorAction SilentlyContinue
    Write-SecurityLog $OutputFolder 'monitoring ended' $reason
    Write-Host "Stopped ($reason). Report:  python perf_report.py `"$run`""
}
