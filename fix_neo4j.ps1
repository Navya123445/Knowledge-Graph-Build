# Neo4j Transaction Log Repair Script
# This script helps fix the corrupted Neo4j transaction log

Write-Host "================================================================================" -ForegroundColor Yellow
Write-Host "NEO4J TRANSACTION LOG REPAIR SCRIPT" -ForegroundColor Yellow
Write-Host "================================================================================" -ForegroundColor Yellow
Write-Host ""

# Step 1: Find Neo4j process
Write-Host "[*] Checking if Neo4j is running..." -ForegroundColor Cyan
$neo4jProcess = Get-Process -Name "neo4j*" -ErrorAction SilentlyContinue

if ($neo4jProcess) {
    Write-Host "[WARN] Neo4j process found. You need to STOP it first." -ForegroundColor Red
    Write-Host "       Process ID: $($neo4jProcess.Id)" -ForegroundColor Yellow
    Write-Host ""
    $stop = Read-Host "Stop Neo4j process now? (Y/N)"
    if ($stop -eq "Y" -or $stop -eq "y") {
        Stop-Process -Id $neo4jProcess.Id -Force
        Write-Host "[OK] Neo4j process stopped" -ForegroundColor Green
        Start-Sleep -Seconds 3
    } else {
        Write-Host "[INFO] Please stop Neo4j manually and run this script again" -ForegroundColor Yellow
        exit
    }
} else {
    Write-Host "[OK] Neo4j is not running" -ForegroundColor Green
}

# Step 2: Find Neo4j data directory
Write-Host ""
Write-Host "[*] Searching for Neo4j data directory..." -ForegroundColor Cyan

$possiblePaths = @(
    "$env:NEO4J_HOME\data",
    "$env:LOCALAPPDATA\Neo4j\data",
    "$env:PROGRAMDATA\Neo4j\data",
    "C:\Program Files\Neo4j\data",
    "C:\Program Files (x86)\Neo4j\data"
)

$dataDir = $null
foreach ($path in $possiblePaths) {
    if (Test-Path $path) {
        $databasesDir = Join-Path $path "databases"
        if (Test-Path $databasesDir) {
            $dataDir = $path
            Write-Host "[OK] Found Neo4j data directory: $dataDir" -ForegroundColor Green
            break
        }
    }
}

if (-not $dataDir) {
    Write-Host "[ERROR] Could not find Neo4j data directory automatically" -ForegroundColor Red
    Write-Host ""
    Write-Host "Please provide the Neo4j data directory path:" -ForegroundColor Yellow
    $dataDir = Read-Host "Path"
    
    if (-not (Test-Path $dataDir)) {
        Write-Host "[ERROR] Path does not exist: $dataDir" -ForegroundColor Red
        exit
    }
}

# Step 3: Find transaction log directory
$transactionDir = Join-Path $dataDir "databases\neo4j\transaction"

if (-not (Test-Path $transactionDir)) {
    Write-Host "[ERROR] Transaction log directory not found: $transactionDir" -ForegroundColor Red
    Write-Host ""
    Write-Host "Please check your Neo4j configuration or provide the transaction log path:" -ForegroundColor Yellow
    $transactionDir = Read-Host "Transaction log path"
}

if (Test-Path $transactionDir) {
    Write-Host "[OK] Found transaction log directory: $transactionDir" -ForegroundColor Green
    
    $txFiles = Get-ChildItem -Path $transactionDir -File
    Write-Host "[INFO] Found $($txFiles.Count) transaction log files" -ForegroundColor Yellow
    
    if ($txFiles.Count -gt 0) {
        Write-Host ""
        Write-Host "================================================================================" -ForegroundColor Red
        Write-Host "[CRITICAL] This will DELETE all transaction log files!" -ForegroundColor Red
        Write-Host "================================================================================" -ForegroundColor Red
        Write-Host ""
        Write-Host "Transaction log directory: $transactionDir" -ForegroundColor Yellow
        Write-Host "Files to delete: $($txFiles.Count)" -ForegroundColor Yellow
        Write-Host ""
        
        $confirm = Read-Host "Delete all transaction log files? (YES to confirm)"
        
        if ($confirm -eq "YES") {
            # Backup first (optional)
            $backupDir = "$transactionDir.backup_$(Get-Date -Format 'yyyyMMdd_HHmmss')"
            Write-Host ""
            Write-Host "[*] Creating backup..." -ForegroundColor Cyan
            Copy-Item -Path $transactionDir -Destination $backupDir -Recurse -Force
            Write-Host "[OK] Backup created: $backupDir" -ForegroundColor Green
            
            # Delete transaction log files
            Write-Host ""
            Write-Host "[*] Deleting transaction log files..." -ForegroundColor Cyan
            Remove-Item -Path "$transactionDir\*" -Force -Recurse
            Write-Host "[OK] Transaction log files deleted" -ForegroundColor Green
            
            Write-Host ""
            Write-Host "================================================================================" -ForegroundColor Green
            Write-Host "[SUCCESS] Transaction log has been reset!" -ForegroundColor Green
            Write-Host "================================================================================" -ForegroundColor Green
            Write-Host ""
            Write-Host "Next steps:" -ForegroundColor Yellow
            Write-Host "1. Start Neo4j server" -ForegroundColor White
            Write-Host "2. Run: python repair_neo4j_database.py" -ForegroundColor White
            Write-Host ""
        } else {
            Write-Host "[INFO] Operation cancelled" -ForegroundColor Yellow
        }
    } else {
        Write-Host "[INFO] Transaction log directory is already empty" -ForegroundColor Green
    }
} else {
    Write-Host "[ERROR] Transaction log directory not found: $transactionDir" -ForegroundColor Red
    Write-Host ""
    Write-Host "Please check your Neo4j installation and configuration." -ForegroundColor Yellow
}

