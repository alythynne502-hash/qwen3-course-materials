param(
    [string]$Tag = (Get-Date -Format "yyyyMMdd_HHmmss")
)

$ErrorActionPreference = "Continue"
$Root = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
$Base = if ($env:QWEN3_WORKSPACE) { (Resolve-Path $env:QWEN3_WORKSPACE).Path } else { Split-Path -Parent $Root }
$PrRepo = if ($env:LLAMA_PR_DIR) { $env:LLAMA_PR_DIR } elseif (Test-Path (Join-Path $Base "llama-p8-pr")) { Join-Path $Base "llama-p8-pr" } else { Join-Path $Base "llama-p6-pr" }
$P6Repo = $PrRepo
$LlamaDir = if ($env:LLAMA_CPP_DIR) { $env:LLAMA_CPP_DIR } else { Join-Path $Base "llama.cpp" }
$ModelsDir = if ($env:QWEN3_MODELS_DIR) { $env:QWEN3_MODELS_DIR } else { Join-Path $Base "models" }
$Model = Join-Path $ModelsDir "Qwen3-0.6B\Qwen3-0.6B-Q4_K_M.gguf"
$CpuExe = Join-Path $LlamaDir "build-cpu\bin\Release\llama-cli.exe"
$CudaExe = Join-Path $LlamaDir "build-cuda\bin\Release\llama-cli.exe"
$TestExe = if (Test-Path (Join-Path $PrRepo "build-upstream-cpu\bin\Release\test-batch-alloc.exe")) {
    Join-Path $PrRepo "build-upstream-cpu\bin\Release\test-batch-alloc.exe"
} else {
    Join-Path $PrRepo "build-pr-cpu-static\bin\Release\test-batch-alloc.exe"
}
$LogDir = Join-Path $Root "results\p7\defense_demo\$Tag"

New-Item -ItemType Directory -Force -Path $LogDir | Out-Null
$env:PYTHONIOENCODING = "utf-8"
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8

function Invoke-Logged {
    param(
        [string]$Name,
        [string]$Exe,
        [string[]]$ArgList,
        [string]$LogPath
    )
    "# command: $Exe $($ArgList -join ' ')" | Out-File -Encoding utf8 $LogPath
    "=== output ===" | Out-File -Append -Encoding utf8 $LogPath
    & $Exe @ArgList 2>&1 | Out-File -Append -Encoding utf8 $LogPath
    $code = $LASTEXITCODE
    if ($null -eq $code) { $code = 0 }
    return [int]$code
}

$summary = @()
$summary += "P7 defense demo"
$summary += "tag: $Tag"
$summary += "time: $(Get-Date -Format o)"
$summary += "root: $Root"
$summary += ""

# 1. environment
$envLog = Join-Path $LogDir "01_environment.txt"
"# P7 defense environment" | Out-File -Encoding utf8 $envLog
"time: $(Get-Date -Format o)" | Out-File -Append -Encoding utf8 $envLog
"" | Out-File -Append -Encoding utf8 $envLog
"=== CPU / OS ===" | Out-File -Append -Encoding utf8 $envLog
Get-CimInstance Win32_Processor | Select-Object Name, NumberOfCores, NumberOfLogicalProcessors, MaxClockSpeed | Format-List | Out-String | Out-File -Append -Encoding utf8 $envLog
Get-CimInstance Win32_OperatingSystem | Select-Object Caption, Version, BuildNumber | Format-List | Out-String | Out-File -Append -Encoding utf8 $envLog
"=== GPU ===" | Out-File -Append -Encoding utf8 $envLog
(& nvidia-smi --query-gpu=name,memory.total,driver_version,compute_cap --format=csv 2>&1) | Out-File -Append -Encoding utf8 $envLog
"=== CPU build ===" | Out-File -Append -Encoding utf8 $envLog
(& cmd.exe /c "`"$CpuExe`" --version 2>&1") | Out-File -Append -Encoding utf8 $envLog
"=== CUDA build ===" | Out-File -Append -Encoding utf8 $envLog
(& cmd.exe /c "`"$CudaExe`" --version 2>&1") | Out-File -Append -Encoding utf8 $envLog
"=== Python ===" | Out-File -Append -Encoding utf8 $envLog
(& python --version 2>&1) | Out-File -Append -Encoding utf8 $envLog
"=== P6 worktree ===" | Out-File -Append -Encoding utf8 $envLog
(& git -C $P6Repo log -1 --format="%H %P %s" 8f85082d29315553268693c570473cdf52484570 2>&1) | Out-File -Append -Encoding utf8 $envLog
(& git -C $P6Repo status --porcelain 2>&1) | Out-File -Append -Encoding utf8 $envLog
$summary += "01_environment`: PASS (recorded; not a pass/fail test)"

if (-not (Test-Path $Model)) {
    $summary += "FATAL: model not found: $Model"
    $summary | Out-File -Encoding utf8 (Join-Path $LogDir "summary.txt")
    Write-Output "model not found: $Model"
    exit 2
}

# 2. CPU inference
$cpuLog = Join-Path $LogDir "02_cpu_inference.txt"
$cpuArgs = @("-m", $Model, "-p", "Hello", "-n", "8", "-t", "8", "--temp", "0", "--no-warmup")
$cpuCode = Invoke-Logged -Name "cpu_inference" -Exe $CpuExe -ArgList $cpuArgs -LogPath $cpuLog
$summary += "02_cpu_inference`t$cpuCode`t$(if ($cpuCode -eq 0) {'PASS'} else {'FAIL'})`t$cpuLog"

# 3. CUDA inference
$cudaLog = Join-Path $LogDir "03_cuda_inference.txt"
$cudaArgs = @("-m", $Model, "-p", "Hello", "-n", "8", "-ngl", "99", "--temp", "0", "--no-warmup")
$cudaCode = Invoke-Logged -Name "cuda_inference" -Exe $CudaExe -ArgList $cudaArgs -LogPath $cudaLog
$summary += "03_cuda_inference`t$cudaCode`t$(if ($cudaCode -eq 0) {'PASS'} else {'FAIL'})`t$cudaLog"

# 4. predicate demo
$predLog = Join-Path $LogDir "04_predicate_demo.txt"
$predCode = Invoke-Logged -Name "predicate_demo" -Exe "python" `
    -ArgList @("scripts\p7\demo_ubatch_predicate.py") -LogPath $predLog
$summary += "04_predicate_demo`t$predCode`t$(if ($predCode -eq 0) {'PASS'} else {'FAIL'})`t$predLog"

# 5. evidence trace
$eviLog = Join-Path $LogDir "05_evidence_trace.txt"
$eviCode = Invoke-Logged -Name "evidence_trace" -Exe "python" `
    -ArgList @("scripts\p7\demo_experiment_evidence.py") -LogPath $eviLog
$summary += "05_evidence_trace`t$eviCode`t$(if ($eviCode -eq 0) {'PASS'} else {'FAIL'})`t$eviLog"

# 6. native test
$testLog = Join-Path $LogDir "06_native_test.txt"
$testCode = Invoke-Logged -Name "native_test" -Exe $TestExe -ArgList @() -LogPath $testLog
$summary += "06_native_test`t$testCode`t$(if ($testCode -eq 0) {'PASS'} else {'FAIL'})`t$testLog"

# 7. patch scope
$gitLog = Join-Path $LogDir "07_patch_scope.txt"
$gitCode = Invoke-Logged -Name "patch_scope" -Exe "git" `
    -ArgList @("-C", $P6Repo, "show", "--stat", "--oneline", "8f85082d29315553268693c570473cdf52484570") `
    -LogPath $gitLog
$summary += "07_patch_scope`t$gitCode`t$(if ($gitCode -eq 0) {'PASS'} else {'FAIL'})`t$gitLog"

$summary += ""
$failCount = @($summary | Where-Object { $_ -match "`tFAIL$|\tFAIL\t" } | ForEach-Object { $_ }).Count
$summary += "overall: $(if ($failCount -eq 0) {'PASS'} else {'FAIL'})"
$summary | Out-File -Encoding utf8 (Join-Path $LogDir "summary.txt")

Write-Output $LogDir
$summary | ForEach-Object { Write-Output $_ }
