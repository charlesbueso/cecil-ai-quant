# Pull Cecil's backups from the Pi Zero to this PC (run at logon by a scheduled task).
#
# 1. Asks the Zero for a fresh SQLite snapshot (consistent, safe while Cecil runs).
# 2. Copies the snapshots and the uploaded images into $Dest.
# Waits for the network/Tailscale after boot; logs to $Dest\pull.log.

param(
    [string]$HostAlias = "cecil",            # ssh alias from ~/.ssh/config (Tailscale)
    [string]$Dest = "B:\cecil-backup",
    [int]$WaitMinutes = 10
)

$ErrorActionPreference = "Stop"
New-Item -ItemType Directory -Force -Path $Dest | Out-Null
$log = Join-Path $Dest "pull.log"
function Write-Log($msg) { "$(Get-Date -Format 's')  $msg" | Out-File -FilePath $log -Append -Encoding utf8 }

$ssh = "$env:WINDIR\System32\OpenSSH\ssh.exe"
$scp = "$env:WINDIR\System32\OpenSSH\scp.exe"
$opts = @("-o", "BatchMode=yes", "-o", "ConnectTimeout=20")

# Wait until the Zero answers (Wi-Fi/Tailscale may still be coming up after boot).
$deadline = (Get-Date).AddMinutes($WaitMinutes)
while ($true) {
    & $ssh @opts $HostAlias "true" 2>$null
    if ($LASTEXITCODE -eq 0) { break }
    if ((Get-Date) -gt $deadline) { Write-Log "FAILED: $HostAlias unreachable for $WaitMinutes min"; exit 1 }
    Start-Sleep -Seconds 30
}

try {
    # Fresh snapshot of today's database.
    & $ssh @opts $HostAlias "CECIL_DATA_DIR=~/cecil-data ~/cecil/.venv/bin/cecil backup ~/cecil-data/backups --keep-daily 30 --keep-weekly 52"
    if ($LASTEXITCODE -ne 0) { throw "remote snapshot failed ($LASTEXITCODE)" }

    # Copy snapshots + uploads into a staging folder, then swap it in.
    $stage = Join-Path $Dest ".incoming"
    if (Test-Path $stage) { Remove-Item -Recurse -Force $stage }
    New-Item -ItemType Directory -Force -Path $stage | Out-Null
    & $scp @opts -r -q "${HostAlias}:cecil-data/backups" "${HostAlias}:cecil-data/uploads" $stage
    if ($LASTEXITCODE -ne 0) { throw "copy failed ($LASTEXITCODE)" }

    foreach ($name in "backups", "uploads") {
        $src = Join-Path $stage $name
        if (Test-Path $src) {
            $dst = Join-Path $Dest $name
            if (Test-Path $dst) { Remove-Item -Recurse -Force $dst }
            Move-Item $src $dst
        }
    }
    Remove-Item -Recurse -Force $stage
    $n = (Get-ChildItem -Recurse -File (Join-Path $Dest "backups")).Count
    Write-Log "OK: $n snapshot file(s) in $Dest\backups"
} catch {
    Write-Log "FAILED: $_"
    exit 1
}
