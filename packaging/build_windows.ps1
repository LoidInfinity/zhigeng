[CmdletBinding()]
param(
    [string]$Python = "python",
    [string]$PythonVersion = "3.13.1",
    [string]$PyInstallerVersion = "6.22.3"
)

$ErrorActionPreference = "Stop"
$Root = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
Set-Location -LiteralPath $Root

$Venv = Join-Path $Root ".build-venv"
$VenvPython = Join-Path $Venv "Scripts\python.exe"
if (-not (Test-Path -LiteralPath $VenvPython)) {
    Write-Host "Creating build virtual environment..."
    & $Python -m venv $Venv
    if ($LASTEXITCODE -ne 0) { throw "Failed to create the build virtual environment." }
}

Write-Host "Installing PyInstaller..."
& $VenvPython -m pip install --disable-pip-version-check --quiet --upgrade pip
& $VenvPython -m pip install --disable-pip-version-check --quiet "pyinstaller==$PyInstallerVersion"
if ($LASTEXITCODE -ne 0) { throw "Failed to install PyInstaller." }

$BuildRoot = Join-Path $Root "build"
$EmbedDir = Join-Path $BuildRoot "python-embed"
$EmbedExe = Join-Path $EmbedDir "python.exe"
if (-not (Test-Path -LiteralPath $EmbedExe)) {
    New-Item -ItemType Directory -Force -Path $EmbedDir | Out-Null
    $ZipPath = Join-Path $BuildRoot "python-$PythonVersion-embed-amd64.zip"
    $Url = "https://www.python.org/ftp/python/$PythonVersion/python-$PythonVersion-embed-amd64.zip"
    Write-Host "Downloading Python $PythonVersion embeddable runtime..."
    Invoke-WebRequest -Uri $Url -OutFile $ZipPath
    Expand-Archive -LiteralPath $ZipPath -DestinationPath $EmbedDir -Force
}
if (-not (Test-Path -LiteralPath $EmbedExe)) {
    throw "The embeddable Python runtime was not extracted correctly."
}

$Dist = Join-Path $Root "dist"
$Work = Join-Path $BuildRoot "pyinstaller"
$Spec = Join-Path $BuildRoot "spec"
New-Item -ItemType Directory -Force -Path $Dist, $Work, $Spec | Out-Null

$Icon = Join-Path $Root "web\icons\zhigeng.ico"
$WebDir = Join-Path $Root "web"
$TemplatesDir = Join-Path $Root "templates"
$PyInstallerArgs = @(
    "-m", "PyInstaller",
    "--noconfirm",
    "--clean",
    "--onefile",
    "--console",
    "--name", "Zhigeng",
    "--icon", $Icon,
    "--add-data", "$WebDir;web",
    "--add-data", "$TemplatesDir;templates",
    "--add-data", "$EmbedDir;python",
    "--paths", $Root,
    "--distpath", $Dist,
    "--workpath", $Work,
    "--specpath", $Spec,
    (Join-Path $Root "app.py")
)
Write-Host "Building Zhigeng.exe (this can take a minute)..."
& $VenvPython @PyInstallerArgs
if ($LASTEXITCODE -ne 0) { throw "PyInstaller build failed." }

$Exe = Join-Path $Dist "Zhigeng.exe"
if (-not (Test-Path -LiteralPath $Exe)) {
    throw "Build finished but Zhigeng.exe was not found."
}
Copy-Item -LiteralPath (Join-Path $Root "README.md") -Destination (Join-Path $Dist "README.md") -Force
$PythonLicense = Join-Path $EmbedDir "LICENSE.txt"
if (Test-Path -LiteralPath $PythonLicense) {
    Copy-Item -LiteralPath $PythonLicense -Destination (Join-Path $Dist "Python-LICENSE.txt") -Force
}

$InitFile = Get-Content -LiteralPath (Join-Path $Root "zhigeng\__init__.py") -Raw
$VersionMatch = [regex]::Match($InitFile, '__version__\s*=\s*"([^"]+)"')
$Version = if ($VersionMatch.Success) { $VersionMatch.Groups[1].Value } else { "dev" }
$ReleaseDir = Join-Path $Dist "Zhigeng-$Version-windows-x64"
if (Test-Path -LiteralPath $ReleaseDir) { Remove-Item -LiteralPath $ReleaseDir -Recurse -Force }
New-Item -ItemType Directory -Force -Path $ReleaseDir | Out-Null
Copy-Item -LiteralPath $Exe -Destination $ReleaseDir
Copy-Item -LiteralPath (Join-Path $Dist "README.md") -Destination $ReleaseDir
if (Test-Path -LiteralPath $PythonLicense) {
    Copy-Item -LiteralPath $PythonLicense -Destination (Join-Path $ReleaseDir "Python-LICENSE.txt")
}
$ZipOut = Join-Path $Dist "Zhigeng-$Version-windows-x64.zip"
if (Test-Path -LiteralPath $ZipOut) { Remove-Item -LiteralPath $ZipOut -Force }
Compress-Archive -Path (Join-Path $ReleaseDir "*") -DestinationPath $ZipOut -CompressionLevel Optimal

Write-Host ""
Write-Host "Built:   $Exe"
Write-Host "Release: $ZipOut"
