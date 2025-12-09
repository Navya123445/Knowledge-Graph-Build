# Comprehensive Git Push and Verification Script
# Run this script to ensure all changes are pushed to GitHub

$ErrorActionPreference = 'Stop'
$repoPath = "c:\Users\Admin\Desktop\ontology_multi_tenant"

Write-Host "========================================" -ForegroundColor Cyan
Write-Host "GitHub Push Verification Script" -ForegroundColor Cyan
Write-Host "========================================`n" -ForegroundColor Cyan

Set-Location $repoPath

# Step 1: Verify remote
Write-Host "[1/6] Checking remote configuration..." -ForegroundColor Yellow
$remoteUrl = git config --get remote.origin.url
if (-not $remoteUrl) {
    Write-Host "Setting remote origin..." -ForegroundColor Yellow
    git remote add origin https://github.com/Qlaws-Tech/Ontology_schema_complete.git
} else {
    Write-Host "Remote URL: $remoteUrl" -ForegroundColor Green
}

# Step 2: Check current branch
Write-Host "`n[2/6] Checking current branch..." -ForegroundColor Yellow
$currentBranch = git branch --show-current
Write-Host "Current branch: $currentBranch" -ForegroundColor Green

if ($currentBranch -ne "ontology_multi_tenant") {
    Write-Host "Switching to ontology_multi_tenant branch..." -ForegroundColor Yellow
    git checkout ontology_multi_tenant 2>&1
    if ($LASTEXITCODE -ne 0) {
        Write-Host "Creating ontology_multi_tenant branch..." -ForegroundColor Yellow
        git checkout -b ontology_multi_tenant
    }
}

# Step 3: Fetch latest from remote
Write-Host "`n[3/6] Fetching latest from remote..." -ForegroundColor Yellow
git fetch origin 2>&1 | Out-Null
Write-Host "Fetch completed" -ForegroundColor Green

# Step 4: Stage all changes
Write-Host "`n[4/6] Staging all changes..." -ForegroundColor Yellow
git add -A
$stagedFiles = git status --short
if ($stagedFiles) {
    Write-Host "Staged files:" -ForegroundColor Green
    $stagedFiles | ForEach-Object { Write-Host "  $_" }
} else {
    Write-Host "No changes to stage" -ForegroundColor Yellow
}

# Step 5: Commit changes
Write-Host "`n[5/6] Committing changes..." -ForegroundColor Yellow
$commitMessage = "Update workspace: Performance optimizations, Neo4j batching, hybrid search, code cleanup - $(Get-Date -Format 'yyyy-MM-dd HH:mm:ss')"
git commit -m $commitMessage 2>&1
if ($LASTEXITCODE -eq 0) {
    Write-Host "Commit successful" -ForegroundColor Green
} else {
    Write-Host "No changes to commit (or commit failed)" -ForegroundColor Yellow
}

# Step 6: Push to remote
Write-Host "`n[6/6] Pushing to remote..." -ForegroundColor Yellow
Write-Host "Pushing to: origin/ontology_multi_tenant" -ForegroundColor Cyan
$pushOutput = git push -u origin ontology_multi_tenant 2>&1

if ($LASTEXITCODE -eq 0) {
    Write-Host "`n✅ SUCCESS! Changes pushed to GitHub" -ForegroundColor Green
    Write-Host "Repository: https://github.com/Qlaws-Tech/Ontology_schema_complete/tree/ontology_multi_tenant" -ForegroundColor Cyan
} else {
    Write-Host "`n❌ Push failed. Error output:" -ForegroundColor Red
    Write-Host $pushOutput -ForegroundColor Red
    Write-Host "`nPossible issues:" -ForegroundColor Yellow
    Write-Host "  1. Authentication required (use Personal Access Token)" -ForegroundColor Yellow
    Write-Host "  2. Network connectivity issues" -ForegroundColor Yellow
    Write-Host "  3. Branch protection rules" -ForegroundColor Yellow
}

# Final verification
Write-Host "`n========================================" -ForegroundColor Cyan
Write-Host "Verification" -ForegroundColor Cyan
Write-Host "========================================" -ForegroundColor Cyan
Write-Host "Latest commit:" -ForegroundColor Yellow
git log --oneline -1
Write-Host "`nBranch status:" -ForegroundColor Yellow
git status --short
