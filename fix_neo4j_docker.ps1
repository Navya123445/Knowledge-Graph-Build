# Neo4j Docker Transaction Log Repair Script
# Container: legal_graph_db

Write-Host "================================================================================" -ForegroundColor Yellow
Write-Host "NEO4J DOCKER TRANSACTION LOG REPAIR" -ForegroundColor Yellow
Write-Host "================================================================================" -ForegroundColor Yellow
Write-Host ""
Write-Host "Container: legal_graph_db" -ForegroundColor Cyan
Write-Host ""

# Option 1: Restart container (simplest - resets transaction log)
Write-Host "[*] Option 1: Restart container (recommended)" -ForegroundColor Green
Write-Host "    This will reset the transaction log on restart" -ForegroundColor White
Write-Host ""
$restart = Read-Host "Restart Neo4j container now? (Y/N)"
if ($restart -eq "Y" -or $restart -eq "y") {
    Write-Host ""
    Write-Host "[*] Stopping container..." -ForegroundColor Cyan
    docker stop legal_graph_db
    Start-Sleep -Seconds 3
    
    Write-Host "[*] Starting container..." -ForegroundColor Cyan
    docker start legal_graph_db
    Start-Sleep -Seconds 5
    
    Write-Host "[OK] Container restarted" -ForegroundColor Green
    Write-Host ""
    Write-Host "[*] Waiting for Neo4j to be ready..." -ForegroundColor Cyan
    Start-Sleep -Seconds 10
    
    Write-Host ""
    Write-Host "================================================================================" -ForegroundColor Green
    Write-Host "[SUCCESS] Neo4j container restarted!" -ForegroundColor Green
    Write-Host "================================================================================" -ForegroundColor Green
    Write-Host ""
    Write-Host "Next step: Run verification script" -ForegroundColor Yellow
    Write-Host "python repair_neo4j_database.py" -ForegroundColor Cyan
    Write-Host ""
    exit
}

# Option 2: Delete transaction log files inside container
Write-Host ""
Write-Host "[*] Option 2: Delete transaction log files inside container" -ForegroundColor Yellow
Write-Host "    This requires accessing the container filesystem" -ForegroundColor White
Write-Host ""

# Get volume mount
Write-Host "[*] Finding volume mount..." -ForegroundColor Cyan
$mountInfo = docker inspect legal_graph_db --format '{{range .Mounts}}{{.Source}} -> {{.Destination}}{{println}}{{end}}'
Write-Host $mountInfo

# Try to find the data volume
$volumes = docker volume ls --format "{{.Name}}" | Select-String -Pattern "neo4j|legal"
if ($volumes) {
    Write-Host ""
    Write-Host "[*] Found Docker volumes:" -ForegroundColor Cyan
    $volumes | ForEach-Object { Write-Host "   $_" -ForegroundColor White }
    Write-Host ""
    Write-Host "To delete transaction log, run:" -ForegroundColor Yellow
    Write-Host "docker exec legal_graph_db rm -rf /var/lib/neo4j/data/databases/neo4j/transaction/*" -ForegroundColor Cyan
    Write-Host ""
    Write-Host "Then restart container:" -ForegroundColor Yellow
    Write-Host "docker restart legal_graph_db" -ForegroundColor Cyan
} else {
    Write-Host ""
    Write-Host "[INFO] To delete transaction log manually:" -ForegroundColor Yellow
    Write-Host "1. docker exec -it legal_graph_db bash" -ForegroundColor Cyan
    Write-Host "2. rm -rf /var/lib/neo4j/data/databases/neo4j/transaction/*" -ForegroundColor Cyan
    Write-Host "3. exit" -ForegroundColor Cyan
    Write-Host "4. docker restart legal_graph_db" -ForegroundColor Cyan
}

Write-Host ""

