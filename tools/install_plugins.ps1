# Installs the Resolume plugins built from this checkout (MoirePattern.dll, MoireSynth.dll) into
# every Resolume Arena / Avenue "Extra Effects" folder, backing up the ones there first. Or, with
# -Check, says whether the installed plugins are the built ones, without changing anything.
#
#   powershell -File tools\install_plugins.ps1             # build, back up, install
#   powershell -File tools\install_plugins.ps1 -SkipBuild  # install build\resolume\Release as it is
#   powershell -File tools\install_plugins.ps1 -Check      # exit 1 when an installed plugin isn't the built one
#
# Run it after changing anything under resolume/: until then Resolume keeps the old plugins.
# Each plugin's version (Magic Moire Studio <APP_VERSION> (<commit>), resolume/MoireInfo.h) is
# read from the DLL itself. Documents is found through Windows, so a OneDrive-redirected one
# works. Resolume can stay open: it loads the new plugins when it restarts.
param(
    [switch]$Check,
    [switch]$SkipBuild,
    [string]$Documents = [Environment]::GetFolderPath("MyDocuments"),
    [string]$BuildDir = ""
)
$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
if (-not $BuildDir) { $BuildDir = Join-Path $Root "build\resolume\Release" }
$Plugins = "MoirePattern.dll", "MoireSynth.dll"

function Get-PluginVersion([string]$Path) {
    $text = [Text.Encoding]::GetEncoding(28591).GetString([IO.File]::ReadAllBytes($Path))
    $m = [regex]::Match($text, "Magic Moire Studio ([0-9][^ \x00]*) \(([^)\x00]+)\)")
    if ($m.Success) { return "$($m.Groups[1].Value) ($($m.Groups[2].Value))" }
    return "unversioned (file dated $((Get-Item $Path).LastWriteTime.ToString('yyyy-MM-dd HH:mm')))"
}

function Get-CMake {
    $cmd = Get-Command cmake -ErrorAction SilentlyContinue
    if ($cmd) { return $cmd.Source }
    $cache = Join-Path $Root "build\resolume\CMakeCache.txt"
    if (Test-Path $cache) {
        $line = Select-String -Path $cache -Pattern "^CMAKE_COMMAND:INTERNAL=(.+)$" | Select-Object -First 1
        if ($line) { return $line.Matches[0].Groups[1].Value }
    }
    throw "cmake not found: put it on PATH (it comes with Visual Studio's C++ tools)."
}

# The Extra Effects folders of the Resolume apps installed for this user.
$targets = @("Arena", "Avenue" | ForEach-Object { Join-Path $Documents "Resolume $_" } | Where-Object { Test-Path $_ })
if ($targets.Count -eq 0) { throw "No Resolume Arena or Avenue folder in $Documents." }

if (-not $Check -and -not $SkipBuild) {
    $cmake = Get-CMake
    & $cmake -S (Join-Path $Root "resolume") -B (Join-Path $Root "build\resolume")
    if ($LASTEXITCODE) { throw "cmake configure failed." }
    & $cmake --build (Join-Path $Root "build\resolume") --config Release
    if ($LASTEXITCODE) { throw "cmake build failed." }
}
foreach ($p in $Plugins) {
    if (-not (Test-Path (Join-Path $BuildDir $p))) { throw "$p isn't built in $BuildDir." }
}

if ($Check) {
    $stale = 0
    foreach ($t in $targets) {
        foreach ($p in $Plugins) {
            $built = Join-Path $BuildDir $p
            $installed = Join-Path $t "Extra Effects\$p"
            if (-not (Test-Path $installed)) {
                "MISSING  $installed"; $stale++
            } elseif ((Get-FileHash $installed).Hash -ne (Get-FileHash $built).Hash) {
                "STALE    $installed is $(Get-PluginVersion $installed); built is $(Get-PluginVersion $built)"; $stale++
            } else {
                "OK       $installed is $(Get-PluginVersion $installed)"
            }
        }
    }
    if ($stale) { "Run tools\install_plugins.ps1 to install the built plugins." }
    exit [int]($stale -gt 0)
}

$running = @(Get-Process -ErrorAction SilentlyContinue | Where-Object { $_.ProcessName -in "Arena", "Avenue" })
$stamp = Get-Date -Format "yyyy-MM-dd_HHmmss"
foreach ($t in $targets) {
    $fx = Join-Path $t "Extra Effects"
    New-Item -ItemType Directory -Force $fx | Out-Null
    # outside Extra Effects, or Resolume would load the old copies too
    $backup = Join-Path $t "Moire plugins backup\$stamp"
    foreach ($p in $Plugins) {
        $built = Join-Path $BuildDir $p
        $installed = Join-Path $fx $p
        if (Test-Path $installed) {
            if ((Get-FileHash $installed).Hash -eq (Get-FileHash $built).Hash) {
                "Already installed: $installed, $(Get-PluginVersion $installed)"; continue
            }
            New-Item -ItemType Directory -Force $backup | Out-Null
            $old = Get-PluginVersion $installed
            try { Move-Item $installed (Join-Path $backup $p) }
            catch { throw "Couldn't move $installed aside (close Resolume and try again): $($_.Exception.Message)" }
            "Backed up $old to $backup"
        }
        Copy-Item $built $installed
        if ((Get-FileHash $installed).Hash -ne (Get-FileHash $built).Hash) { throw "$installed doesn't match $built after copying." }
        "Installed $installed, $(Get-PluginVersion $installed)"
    }
}
if ($running.Count) { "Resolume is running: restart it to load the new plugins." }
