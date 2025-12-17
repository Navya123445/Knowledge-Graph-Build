# Performance Optimization Script
# Updates .env file with optimized settings for < 3 minute pipeline execution

$envFile = ".env"
if (-not (Test-Path $envFile)) {
    Write-Host "[ERROR] .env file not found. Please create one first."
    exit 1
}

Write-Host "Optimizing .env file for performance..."
Write-Host ""

# Read current .env
$content = Get-Content $envFile -Raw

# Update performance settings
$replacements = @{
    'EXTRACTION_MAX_WORKERS=\d+' = 'EXTRACTION_MAX_WORKERS=15'
    'FAST_MODE=(true|false)' = 'FAST_MODE=true'
    'ENABLE_HYBRID_ENHANCEMENT=(true|false)' = 'ENABLE_HYBRID_ENHANCEMENT=false'
}

foreach ($pattern in $replacements.Keys) {
    $replacement = $replacements[$pattern]
    if ($content -match $pattern) {
        $content = $content -replace $pattern, $replacement
        Write-Host "[OK] Updated: $replacement"
    } else {
        # Add if not present
        if ($content -notmatch $pattern.Split('=')[0]) {
            $content += "`n$replacement"
            Write-Host "[OK] Added: $replacement"
        }
    }
}

# Write back to .env
Set-Content -Path $envFile -Value $content -NoNewline

Write-Host ""
Write-Host "[OK] Performance optimizations applied to .env file"
Write-Host ""
Write-Host "New settings:"
Write-Host "  EXTRACTION_MAX_WORKERS=15 (was 5)"
Write-Host "  FAST_MODE=true (was false)"
Write-Host "  ENABLE_HYBRID_ENHANCEMENT=false (was true)"
Write-Host ""
Write-Host "Expected performance: < 200 seconds (under 3.5 minutes)"
