# Deadline Doctor demo session - one command for recording.
#
#   .\scripts\demo-session.ps1                  # trace the semaphore variant on QNX, decode, analyze, open
#   .\scripts\demo-session.ps1 -Variant mutex-pi # same for the priority-inheritance variant
#   .\scripts\demo-session.ps1 -Compare          # sem vs mutex-pi before/after report
#   .\scripts\demo-session.ps1 -DecodeOnly -Variant sem
#
# Requires: the QNX VM reachable on localhost:2222 (scripts/boot-qemu.sh), WSL, QNX SDP at C:\qnx800.
param(
    [ValidateSet("sem", "mutex-pi", "mutex-none")] [string]$Variant = "sem",
    [int]$Seconds = 6,
    [switch]$Compare,
    [switch]$DecodeOnly,
    [switch]$NoOpen
)

$ErrorActionPreference = "Stop"
$repo = Split-Path -Parent $PSScriptRoot
$repoWsl = "/mnt/c" + ($repo -replace '^C:', '' -replace '\\', '/')
$samples = Join-Path $repo "samples"

function Decode-Trace([string]$name) {
    $env:QNX_HOST = "C:\qnx800\host\win64\x86_64"
    $env:QNX_TARGET = "C:\qnx800\target\qnx"
    $env:PATH = "$env:QNX_HOST\usr\bin;$env:PATH"
    Write-Host ""
    Write-Host "=== decode samples\$name.kev ===" -ForegroundColor Cyan
    & traceprinter -f (Join-Path $samples "$name.kev") -o (Join-Path $samples "$name.trace.txt")
}

if (-not $DecodeOnly) {
    foreach ($v in $(if ($Compare) { @("sem", "mutex-pi") } else { @($Variant) })) {
        Write-Host ""
        Write-Host "=== capture '$v' on QNX ===" -ForegroundColor Cyan
        wsl -d Ubuntu -- bash "$repoWsl/scripts/demo-capture.sh" $v $Seconds
        Decode-Trace $v
    }
}

Push-Location $repo
try {
    if ($Compare) {
        $args = @("compare", "samples\sem.trace.txt", "samples\mutex-pi.trace.txt",
                  "--rules", "samples\rules.json", "--out", "compare.html")
    } else {
        $args = @("analyze", "samples\$Variant.trace.txt",
                  "--rules", "samples\rules.json", "--out", "$Variant.html")
    }
    if (-not $NoOpen) { $args += "--open" }
    python -m dd @args
} finally {
    Pop-Location
}
