<#
.SYNOPSIS
    One-shot setup to get a local project folder onto GitHub.

.DESCRIPTION
    Idempotent — safe to re-run. It will:
      1. git init this folder if it isn't already a repo.
      2. Warn about tracked .env files and any file over GitHub's 100MB limit.
      3. Commit any pending changes (only if there's something to commit).
      4. Rename the current branch to the target branch name (default: main).
      5. Add/update the "origin" remote to the URL you pass in.
      6. Push and set upstream tracking.

    It never force-pushes and never deletes anything — if a step looks unsafe
    (e.g. origin already has commits that would conflict), it stops and tells
    you what to do manually instead of guessing.

.PARAMETER RepoUrl
    The GitHub repo URL, e.g. https://github.com/username/repo.git
    Create this as an EMPTY repo on github.com first (no README/.gitignore/license).

.PARAMETER Branch
    Branch name to push as. Defaults to "main".

.EXAMPLE
    .\scripts\setup-github.ps1 -RepoUrl "https://github.com/username/repo.git"
#>

param(
    [Parameter(Mandatory = $true)]
    [string]$RepoUrl,

    [string]$Branch = "main"
)

$ErrorActionPreference = "Stop"

function Write-Step($msg) { Write-Host "`n==> $msg" -ForegroundColor Cyan }
function Write-Warn($msg) { Write-Host "WARNING: $msg" -ForegroundColor Yellow }
function Write-Ok($msg)   { Write-Host $msg -ForegroundColor Green }

# ── 1. Ensure this is a git repo ──────────────────────────────────────────
Write-Step "Checking git repo state"
$isRepo = $true
try { git rev-parse --is-inside-work-tree *> $null } catch { $isRepo = $false }

if (-not $isRepo) {
    Write-Host "No git repo found here — running 'git init'."
    git init
} else {
    Write-Ok "Already a git repository."
}

# ── 2. Safety checks: secrets and oversized files ─────────────────────────
Write-Step "Checking for tracked secrets (.env files)"
$trackedEnv = git ls-files | Select-String -Pattern '(^|/)\.env(\.|$)'
if ($trackedEnv) {
    Write-Warn "These look like tracked env/secret files — remove them before pushing:"
    $trackedEnv | ForEach-Object { Write-Host "  $_" }
    $confirm = Read-Host "Continue anyway? (y/N)"
    if ($confirm -ne "y") { Write-Host "Aborted."; exit 1 }
} else {
    Write-Ok "No tracked .env files found."
}

Write-Step "Checking for files over GitHub's 100MB limit"
$bigFiles = git ls-files | ForEach-Object {
    if (Test-Path $_) {
        $size = (Get-Item $_).Length
        if ($size -gt 100MB) { [PSCustomObject]@{ Path = $_; MB = [math]::Round($size / 1MB, 1) } }
    }
}
if ($bigFiles) {
    Write-Warn "These tracked files exceed 100MB — GitHub will reject the push unless you use Git LFS or .gitignore them:"
    $bigFiles | ForEach-Object { Write-Host "  $($_.Path) ($($_.MB) MB)" }
    $confirm = Read-Host "Continue anyway? (y/N)"
    if ($confirm -ne "y") { Write-Host "Aborted."; exit 1 }
} else {
    Write-Ok "No files over 100MB."
}

# ── 3. Commit any pending changes ─────────────────────────────────────────
Write-Step "Checking for uncommitted changes"
$status = git status --porcelain
if ($status) {
    git add -A
    $msg = Read-Host "Commit message (leave blank for 'Initial commit')"
    if ([string]::IsNullOrWhiteSpace($msg)) { $msg = "Initial commit" }
    git commit -m $msg
    Write-Ok "Committed."
} else {
    Write-Ok "Nothing to commit — working tree clean."
}

# Bail out early if there's still nothing committed at all (empty repo, no commits yet)
$hasCommits = $true
try { git rev-parse HEAD *> $null } catch { $hasCommits = $false }
if (-not $hasCommits) {
    Write-Warn "No commits exist yet and there was nothing to commit. Add some files first, then re-run this script."
    exit 1
}

# ── 4. Rename current branch to the target branch ─────────────────────────
Write-Step "Setting branch name to '$Branch'"
$currentBranch = git rev-parse --abbrev-ref HEAD
if ($currentBranch -ne $Branch) {
    git branch -m $currentBranch $Branch
    Write-Ok "Renamed '$currentBranch' -> '$Branch'."
} else {
    Write-Ok "Already on '$Branch'."
}

# ── 5. Add or update the "origin" remote ──────────────────────────────────
Write-Step "Configuring remote 'origin'"
$existingRemote = git remote 2>$null | Select-String -Pattern '^origin$'
if ($existingRemote) {
    $currentUrl = git remote get-url origin
    if ($currentUrl -ne $RepoUrl) {
        Write-Host "origin currently points to: $currentUrl"
        $confirm = Read-Host "Update it to $RepoUrl ? (y/N)"
        if ($confirm -eq "y") {
            git remote set-url origin $RepoUrl
            Write-Ok "origin updated."
        } else {
            Write-Host "Keeping existing origin URL."
        }
    } else {
        Write-Ok "origin already set to $RepoUrl."
    }
} else {
    git remote add origin $RepoUrl
    Write-Ok "origin added -> $RepoUrl"
}

# ── 6. Push ────────────────────────────────────────────────────────────────
Write-Step "Checking whether the remote already has commits"
$remoteRefs = git ls-remote origin $Branch 2>$null
if ($remoteRefs) {
    Write-Warn "origin/$Branch already has commits. Refusing to force-push."
    Write-Host "Review the remote history first, then push manually, e.g.:"
    Write-Host "  git fetch origin"
    Write-Host "  git merge origin/$Branch   # or rebase, resolve conflicts as needed"
    Write-Host "  git push -u origin $Branch"
    exit 1
}

Write-Step "Pushing '$Branch' to origin"
git push -u origin $Branch
Write-Ok "`nDone. Repo is live at: $($RepoUrl -replace '\.git$','')"
