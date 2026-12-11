param(
    [string]$ProjectRoot = (Get-Item $PSScriptRoot).Parent.Parent.Parent.FullName,
    [int]$Parallel = 2
)

$ErrorActionPreference = 'Stop'

$llamaRoot = Join-Path $ProjectRoot 'llama.cpp'
$materialsRoot = (Get-Item $PSScriptRoot).Parent.Parent.FullName
$buildDir = Join-Path $llamaRoot 'build-cpu'
$resultDir = Join-Path $materialsRoot 'results\p1\build'
$envDir = Join-Path $materialsRoot 'results\p1\environment'
New-Item -ItemType Directory -Force -Path $resultDir, $envDir | Out-Null

function Write-Step([string]$Text) {
    Write-Host ""
    Write-Host "=== $Text ==="
}

function Get-FreeMemoryGb {
    $os = Get-CimInstance Win32_OperatingSystem
    return [math]::Round($os.FreePhysicalMemory / 1MB, 2)
}

function Import-VsEnvironment([string]$VsDevCmd) {
    $lines = & cmd.exe /d /s /c "`"$VsDevCmd`" -arch=x64 -host_arch=x64 >nul && set"
    foreach ($line in $lines) {
        $idx = $line.IndexOf('=')
        if ($idx -gt 0) {
            $name = $line.Substring(0, $idx)
            $value = $line.Substring($idx + 1)
            Set-Item -Path "Env:$name" -Value $value
        }
    }
}

function Invoke-Captured([string]$Exe, [string[]]$Arguments, [string]$LogPath) {
    $stdout = [System.IO.Path]::GetTempFileName()
    $stderr = [System.IO.Path]::GetTempFileName()
    try {
        $proc = Start-Process -FilePath $Exe -ArgumentList $Arguments -NoNewWindow -Wait -PassThru `
            -RedirectStandardOutput $stdout -RedirectStandardError $stderr
        Add-Content -Path $LogPath -Value ("COMMAND: `"$Exe`" " + ($Arguments -join ' '))
        Add-Content -Path $LogPath -Value "----- stdout -----"
        Get-Content -Path $stdout -ErrorAction SilentlyContinue | Add-Content -Path $LogPath
        Add-Content -Path $LogPath -Value "----- stderr -----"
        Get-Content -Path $stderr -ErrorAction SilentlyContinue | Add-Content -Path $LogPath
        Add-Content -Path $LogPath -Value ("EXIT CODE: " + $proc.ExitCode)
        Write-Host (Get-Content -Path $stdout -Raw -ErrorAction SilentlyContinue)
        $errText = Get-Content -Path $stderr -Raw -ErrorAction SilentlyContinue
        if ($errText) { Write-Host $errText }
        return $proc.ExitCode
    } finally {
        Remove-Item -Force $stdout, $stderr -ErrorAction SilentlyContinue
    }
}

Write-Step 'Locate source and Visual Studio'
if (-not (Test-Path (Join-Path $llamaRoot 'CMakeLists.txt'))) {
    Write-Error "llama.cpp source not found at $llamaRoot"
    exit 2
}
$vswhere = Join-Path ${env:ProgramFiles(x86)} 'Microsoft Visual Studio\Installer\vswhere.exe'
if (-not (Test-Path $vswhere)) {
    Write-Error "vswhere.exe not found at $vswhere"
    exit 3
}
$vsPath = (& $vswhere -latest -products * -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath).Trim()
if (-not $vsPath) {
    Write-Error 'No Visual Studio installation with the MSVC x64 toolset was found'
    exit 4
}
$vsDevCmd = Join-Path $vsPath 'Common7\Tools\VsDevCmd.bat'
if (-not (Test-Path $vsDevCmd)) {
    Write-Error "VsDevCmd.bat not found at $vsDevCmd"
    exit 5
}
Import-VsEnvironment $vsDevCmd
$clPath = (Get-Command cl.exe -ErrorAction SilentlyContinue).Source
if (-not $clPath) {
    Write-Error 'cl.exe is still unavailable after importing VsDevCmd environment'
    exit 6
}

Write-Step 'Check memory'
$freeGb = Get-FreeMemoryGb
Write-Host "Free physical memory: $freeGb GiB; requested parallel jobs: $Parallel"
if ($freeGb -lt 2.0 -and $Parallel -gt 1) {
    $Parallel = 1
    Write-Warning "Free memory is below 2 GiB; reducing parallel build jobs to 1"
}

Write-Step 'Check Git state'
$branch = (& git -C $llamaRoot branch --show-current).Trim()
$commit = (& git -C $llamaRoot rev-parse HEAD).Trim()
$dirty = & git -C $llamaRoot status --porcelain --untracked-files=no
if ($dirty) {
    Write-Error "Tracked upstream files are modified; refusing to build:`n$dirty"
    exit 7
}

Write-Step 'Record environment'
$envLines = @(
    "timestamp=$((Get-Date).ToString('o'))",
    "llama_branch=$branch",
    "llama_commit=$commit",
    "visual_studio=$vsPath",
    "cl=$clPath",
    "cmake=$((& cmake --version | Select-Object -First 1))",
    "free_memory_gib=$freeGb",
    "parallel_jobs=$Parallel"
)
$envLines | Set-Content -Path (Join-Path $envDir 'environment.txt') -Encoding utf8
$envLines | ForEach-Object { Write-Host $_ }

Write-Step 'Configure CPU build'
$cmake = (Get-Command cmake.exe).Source
$configureArgs = @(
    '-S', $llamaRoot,
    '-B', $buildDir,
    '-G', '"Visual Studio 18 2026"',
    '-A', 'x64',
    '-DGGML_CUDA=OFF',
    '-DLLAMA_BUILD_TOOLS=ON'
)
$configureExit = Invoke-Captured $cmake $configureArgs (Join-Path $resultDir 'cpu_configure.log')
if ($configureExit -ne 0) {
    Write-Error "CMake configure failed with exit code $configureExit"
    exit 8
}

$cache = Join-Path $buildDir 'CMakeCache.txt'
Select-String -Path $cache -Pattern '^(GGML_CUDA|LLAMA_BUILD_TOOLS|CMAKE_GENERATOR|CMAKE_GENERATOR_PLATFORM|CMAKE_CXX_COMPILER|CMAKE_BUILD_TYPE)' |
    ForEach-Object { $_.Line } |
    Set-Content -Path (Join-Path $resultDir 'cpu_cmake_options.txt') -Encoding utf8

Write-Step 'Build CPU Release'
$clock = [System.Diagnostics.Stopwatch]::StartNew()
$buildArgs = @(
    '--build', $buildDir,
    '--config', 'Release',
    '--parallel', "$Parallel",
    '--target', 'llama-cli', 'llama-bench'
)
$buildExit = Invoke-Captured $cmake $buildArgs (Join-Path $resultDir 'cpu_build.log')
$clock.Stop()
Write-Host ("Build elapsed: {0:N1} s" -f $clock.Elapsed.TotalSeconds)
Add-Content -Path (Join-Path $resultDir 'cpu_build.log') -Value ("ELAPSED SECONDS: {0:N1}" -f $clock.Elapsed.TotalSeconds)
if ($buildExit -ne 0) {
    Write-Error "CPU build failed with exit code $buildExit"
    exit 9
}

Write-Step 'Verify build outputs'
$cli = Join-Path $buildDir 'bin\Release\llama-cli.exe'
$bench = Join-Path $buildDir 'bin\Release\llama-bench.exe'
$missing = @()
foreach ($path in @($cli, $bench)) {
    if (Test-Path $path) {
        $item = Get-Item $path
        Write-Host ("FOUND {0} ({1} bytes, {2})" -f $item.FullName, $item.Length, $item.LastWriteTime)
    } else {
        $missing += $path
        Write-Warning "Missing expected output: $path"
    }
}
if ($missing.Count -gt 0) {
    Write-Error 'One or more expected executables were not produced'
    exit 10
}

Write-Host ''
Write-Host 'CPU build completed successfully.'
exit 0
