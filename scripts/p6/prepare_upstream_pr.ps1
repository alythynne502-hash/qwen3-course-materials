<#
.SYNOPSIS
    Prepare a clean rebased upstream PR branch for ggml-org/llama.cpp without force-pushing old history.

.DESCRIPTION
    Run this script from a terminal with working GitHub SSH/HTTPS credentials:
    1. Fetches latest upstream/master.
    2. Creates a clean worktree (llama-p8-pr) and branch (fix/multi-sequence-decode-threadpool-upstream).
    3. Cherry-picks the verified 5-file patch (8f85082d2) and scans all llama_ubatch constructors.
    4. Configures and builds test-batch-alloc (CPU, Release) and runs all assertions.
    5. Optionally pushes the new branch to origin (pass -Push) and prints exact Issue/PR URLs to open.
#>
param(
    [string]$NewBranch = "fix/multi-sequence-decode-threadpool-upstream",
    [string]$PatchCommit = "8f85082d29315553268693c570473cdf52484570",
    [int]$Parallel = 4,
    [switch]$Push
)

$ErrorActionPreference = "Stop"
$MaterialsRoot = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
$WorkspaceRoot = if ($env:QWEN3_WORKSPACE) { (Resolve-Path $env:QWEN3_WORKSPACE).Path } else { Split-Path -Parent $MaterialsRoot }
$CoreRepo = if ($env:LLAMA_CPP_DIR) { $env:LLAMA_CPP_DIR } else { Join-Path $WorkspaceRoot "llama.cpp" }
$WorktreeDir = Join-Path $WorkspaceRoot "llama-p8-pr"

Write-Host "=== 1. Fetching latest upstream/master ===" -ForegroundColor Cyan
git -C $CoreRepo fetch upstream master

$upstreamHead = (git -C $CoreRepo rev-parse upstream/master).Trim()
Write-Host "Latest upstream/master: $upstreamHead"

Write-Host "=== 2. Checking if upstream still uses ubatch.n_tokens > 1 ===" -ForegroundColor Cyan
$predMatch = git -C $CoreRepo show "upstream/master:src/llama-context.cpp" | Select-String -Pattern "ubatch\.n_tokens > 1"
if (-not $predMatch) {
    Write-Warning "upstream/master no longer matches 'ubatch.n_tokens > 1'. Please inspect manually before opening a PR!"
} else {
    Write-Host "Confirmed upstream still contains: $($predMatch[0].Line.Trim())"
}

Write-Host "=== 3. Creating clean worktree $WorktreeDir ($NewBranch) ===" -ForegroundColor Cyan
if (Test-Path $WorktreeDir) {
    Write-Host "Worktree already exists at $WorktreeDir; skipping creation."
} else {
    git -C $CoreRepo worktree add -b $NewBranch $WorktreeDir upstream/master
}

Write-Host "=== 4. Cherry-picking patch $PatchCommit ===" -ForegroundColor Cyan
$existing = git -C $WorktreeDir log -n 1 --format="%s"
if ($existing -notmatch "select the decode threadpool") {
    git -C $WorktreeDir cherry-pick $PatchCommit
    if ($LASTEXITCODE -ne 0) {
        throw "git cherry-pick failed (check git user.name/user.email or conflicts in $WorktreeDir)"
    }
} else {
    Write-Host "Patch already applied on $NewBranch."
}

Write-Host "=== 5. Auditing all llama_ubatch aggregate initializers in src/ ===" -ForegroundColor Cyan
Select-String -Path (Get-ChildItem -Path (Join-Path $WorktreeDir "src") -Recurse -File -Include *.cpp,*.h) -Pattern "llama_ubatch\b.*\{" |
    Select-Object Filename, LineNumber, Line | Format-Table -Wrap -AutoSize

Write-Host "=== 6. Building and running native test-batch-alloc (static on Windows) ===" -ForegroundColor Cyan
$BuildDir = Join-Path $WorktreeDir "build-upstream-cpu"
cmake -S $WorktreeDir -B $BuildDir -DBUILD_SHARED_LIBS=OFF -DGGML_CUDA=OFF -DLLAMA_BUILD_TESTS=ON -DLLAMA_BUILD_EXAMPLES=OFF -DLLAMA_BUILD_SERVER=OFF
if ($LASTEXITCODE -ne 0) {
    throw "cmake configure failed with exit code $LASTEXITCODE"
}
cmake --build $BuildDir --config Release --target test-batch-alloc --parallel $Parallel
if ($LASTEXITCODE -ne 0) {
    throw "cmake build test-batch-alloc failed with exit code $LASTEXITCODE"
}
$TestExe = Join-Path $BuildDir "bin\Release\test-batch-alloc.exe"
& $TestExe
if ($LASTEXITCODE -ne 0) {
    throw "test-batch-alloc failed with exit code $LASTEXITCODE"
}

$NewSha = (git -C $WorktreeDir rev-parse HEAD).Trim()
$PatchOut = Join-Path $MaterialsRoot "source\patches\upstream_rebased.patch"
git -C $WorktreeDir format-patch -1 HEAD --stdout | Out-File -Encoding utf8 $PatchOut
Write-Host "Exported rebased patch to $PatchOut (HEAD: $NewSha)"

if ($Push) {
    Write-Host "=== 7. Pushing $NewBranch to origin (no force-push) ===" -ForegroundColor Cyan
    git -C $WorktreeDir push -u origin $NewBranch
} else {
    Write-Host ""
    Write-Host "Dry-run complete. Re-run with -Push (or run the command below) to push:" -ForegroundColor Yellow
    Write-Host "  git -C `"$WorktreeDir`" push -u origin $NewBranch"
}

Write-Host ""
Write-Host "=== Next steps in browser ===" -ForegroundColor Green
Write-Host "1. Open reproducible Issue at: https://github.com/ggml-org/llama.cpp/issues/new"
Write-Host "   (Draft ready in docs/p6/pr/PR_BODY.md)"
Write-Host "2. Open Pull Request from alythynne502-hash:$NewBranch -> ggml-org/llama.cpp:master"
Write-Host "   Add 'Fixes #<ISSUE_NUM>' and new base SHA ($upstreamHead) + test-batch-alloc PASS log."
