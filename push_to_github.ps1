# PowerShell script to push to GitHub
cd c:\Users\Admin\Desktop\ontology_multi_tenant

Write-Host "=== Git Status ===" -ForegroundColor Cyan
git status

Write-Host "`n=== Current Branch ===" -ForegroundColor Cyan
git branch --show-current

Write-Host "`n=== Remote Configuration ===" -ForegroundColor Cyan
git remote -v

Write-Host "`n=== Staging all changes ===" -ForegroundColor Yellow
git add -A
git status --short

Write-Host "`n=== Committing changes ===" -ForegroundColor Yellow
$commitMessage = "Update workspace: Performance optimizations, Neo4j batching, hybrid search, code cleanup - $(Get-Date -Format 'yyyy-MM-dd HH:mm:ss')"
git commit -m $commitMessage

Write-Host "`n=== Ensuring we're on ontology_multi_tenant branch ===" -ForegroundColor Yellow
git checkout ontology_multi_tenant 2>&1
if ($LASTEXITCODE -ne 0) {
    Write-Host "Creating branch ontology_multi_tenant..." -ForegroundColor Yellow
    git checkout -b ontology_multi_tenant
}

Write-Host "`n=== Pushing to remote ===" -ForegroundColor Green
git push -u origin ontology_multi_tenant 2>&1

Write-Host "`n=== Verification ===" -ForegroundColor Cyan
git log --oneline -1
Write-Host "`nPush completed! Check: https://github.com/Qlaws-Tech/Ontology_schema_complete/tree/ontology_multi_tenant" -ForegroundColor Green
