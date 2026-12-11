param(
    [Parameter(Mandatory = $true)][string]$SourceDir,
    [Parameter(Mandatory = $true)][string]$BuildDir,
    [string]$LogPath = '',
    [string]$Targets = 'llama-server,llama-batched-bench',
    [int]$CudaArch = 89
)

$ErrorActionPreference = 'Stop'

$SourceDir = (Resolve-Path $SourceDir).Path
if (-not (Test-Path (Join-Path $SourceDir 'CMakeLists.txt'))) {
    Write-Error "llama.cpp source not found at $SourceDir"
    exit 2
}
if (-not $LogPath) {
    $LogPath = Join-Path $BuildDir 'p6-build-cuda.log'
}
New-Item -ItemType Directory -Force -Path $BuildDir | Out-Null
$LogDir = Split-Path -Parent $LogPath
if ($LogDir) { New-Item -ItemType Directory -Force -Path $LogDir | Out-Null }

$cmake = (Get-Command cmake.exe -ErrorAction SilentlyContinue).Source
if (-not $cmake) {
    Write-Error 'cmake.exe is not available in PATH'
    exit 3
}
$nvcc = (Get-Command nvcc.exe -ErrorAction SilentlyContinue).Source
if (-not $nvcc) {
    Write-Error 'nvcc.exe is not available in PATH; CUDA build cannot start'
    exit 4
}
Add-Content -Path $LogPath -Value ('NVCC: ' + $nvcc)

Add-Content -Path $LogPath -Value ("COMMAND: cmake -S `"$SourceDir`" -B `"$BuildDir`" -G `"Visual Studio 18 2026`" -A x64 -DBUILD_SHARED_LIBS=ON -DGGML_CUDA=ON -DCMAKE_CUDA_ARCHITECTURES=$CudaArch -DLLAMA_BUILD_TESTS=OFF -DLLAMA_BUILD_EXAMPLES=OFF -DLLAMA_BUILD_SERVER=ON")
& $cmake -S $SourceDir -B $BuildDir -G 'Visual Studio 18 2026' -A x64 `
    -DBUILD_SHARED_LIBS=ON -DGGML_CUDA=ON "-DCMAKE_CUDA_ARCHITECTURES=$CudaArch" `
    -DLLAMA_BUILD_TESTS=OFF -DLLAMA_BUILD_EXAMPLES=OFF -DLLAMA_BUILD_SERVER=ON *>> $LogPath
if ($LASTEXITCODE -ne 0) {
    Add-Content -Path $LogPath -Value ("EXIT CODE (configure): " + $LASTEXITCODE)
    Write-Error "configure failed; see $LogPath"
    exit 5
}

foreach ($target in ($Targets -split ',')) {
    $name = $target.Trim()
    if (-not $name) { continue }
    Add-Content -Path $LogPath -Value ("COMMAND: cmake --build `"$BuildDir`" --config Release --target $name")
    & $cmake --build $BuildDir --config Release --target $name *>> $LogPath
    if ($LASTEXITCODE -ne 0) {
        Add-Content -Path $LogPath -Value ("EXIT CODE ($name): " + $LASTEXITCODE)
        Write-Error "build target $name failed; see $LogPath"
        exit 6
    }
}

Add-Content -Path $LogPath -Value 'EXIT CODE (all): 0'
Write-Host "build ok: $BuildDir (targets: $Targets)"
