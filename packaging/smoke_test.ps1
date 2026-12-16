[CmdletBinding()]
param(
    [string]$ExePath = "",
    [int]$TimeoutSec = 40
)

$ErrorActionPreference = "Stop"
$root = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
if (-not $ExePath) {
    $ExePath = Join-Path $root "dist\Zhigeng.exe"
}
$ExePath = (Resolve-Path -LiteralPath $ExePath).Path

$tempRoot = Join-Path ([System.IO.Path]::GetTempPath()) ("zhigeng-smoke-" + [Guid]::NewGuid().ToString("N"))
$dataDir = Join-Path $tempRoot "data"
$outLog = Join-Path $tempRoot "stdout.log"
$errLog = Join-Path $tempRoot "stderr.log"
New-Item -ItemType Directory -Force -Path $tempRoot | Out-Null

$listener = New-Object System.Net.Sockets.TcpListener([System.Net.IPAddress]::Loopback, 0)
$listener.Start()
$port = ([System.Net.IPEndPoint]$listener.LocalEndpoint).Port
$listener.Stop()

$proc = Start-Process -FilePath $ExePath -ArgumentList @(
    "--no-auth",
    "--no-open",
    "--port=$port",
    "--data-dir=$dataDir"
) -PassThru -WindowStyle Hidden -RedirectStandardOutput $outLog -RedirectStandardError $errLog

$base = "http://127.0.0.1:$port"
try {
    $session = $null
    $deadline = (Get-Date).AddSeconds($TimeoutSec)
    while ((Get-Date) -lt $deadline) {
        if ($proc.HasExited) {
            throw "Packaged executable exited with code $($proc.ExitCode)."
        }
        Start-Sleep -Milliseconds 500
        try {
            $session = Invoke-RestMethod -Uri "$base/api/session" -TimeoutSec 2
            break
        } catch {
        }
    }
    if (-not $session) {
        throw "Timed out waiting for $base/api/session."
    }

    $state = Invoke-RestMethod -Uri "$base/api/state" -TimeoutSec 5
    $templateIds = @($state.templates | ForEach-Object { $_.id })
    foreach ($required in @("github-status", "openai-status", "codex-reset", "stock-close")) {
        if ($templateIds -notcontains $required) {
            throw "Packaged app is missing bundled template '$required'."
        }
    }

    $manifest = @{
        id = "packaged-smoke"
        name = "Packaged smoke"
        version = "1.0.0"
        description = "Verifies the bundled Python runtime in the packaged app."
        runtime = "python"
        entry = "check.py"
        schedule = "0 0 * * *"
        timeoutSec = 10
        config = @{}
        secrets = @()
        dedupeWindowMin = 0
    } | ConvertTo-Json -Compress
    $script = @'
import json
import sys

print(json.dumps({
    "notifications": [{"title": "packaged smoke", "body": "embedded Python works"}],
    "state": {},
    "summary": "python=" + sys.executable,
}))
'@
    $payload = @{
        files = @{
            "notify.json" = $manifest
            "check.py" = $script
        }
    } | ConvertTo-Json -Depth 6 -Compress

    Invoke-RestMethod -Method Post -Uri "$base/api/sources" -ContentType "application/json; charset=utf-8" -Body $payload -TimeoutSec 15 | Out-Null
    $run = Invoke-RestMethod -Method Post -Uri "$base/api/sources/packaged-smoke/run" -TimeoutSec 30
    if ($run.run.status -ne "success") {
        throw "Packaged smoke source failed: $($run.run.error)"
    }
    if ($run.run.summary -notmatch "python\.exe$") {
        throw "Monitor script did not use the bundled Python executable: $($run.run.summary)"
    }
    if ($run.run.summary -match "Zhigeng\.exe$") {
        throw "Monitor script ran with the Zhigeng executable instead of Python."
    }

    Write-Host "Packaged smoke test passed: $($state.templates.Count) templates, monitor interpreter $($run.run.summary)."
}
catch {
    if (Test-Path -LiteralPath $outLog) {
        Write-Host "--- packaged app stdout ---"
        Get-Content -LiteralPath $outLog -Tail 20
    }
    if (Test-Path -LiteralPath $errLog) {
        Write-Host "--- packaged app stderr ---"
        Get-Content -LiteralPath $errLog -Tail 20
    }
    throw
}
finally {
    if ($proc -and -not $proc.HasExited) {
        try {
            & taskkill.exe /PID $proc.Id /T /F | Out-Null
        } catch {
        }
    }
    Start-Sleep -Milliseconds 300
    Remove-Item -LiteralPath $tempRoot -Recurse -Force -ErrorAction SilentlyContinue
}
