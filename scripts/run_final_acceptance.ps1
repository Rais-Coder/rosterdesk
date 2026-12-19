param(
    [ValidateSet('local','production-readonly','full')][string]$Mode = 'local',
    [string[]]$Category,
    [switch]$LocalIntegration,
    [switch]$NetworkAudits,
    [switch]$PrivateDbCheck,
    [switch]$Credentials,
    [switch]$ConfirmProductionMutations,
    [string]$ReportDir
)
$ErrorActionPreference = 'Stop'
Push-Location (Join-Path $PSScriptRoot '..')
try {
    $runnerArgs = @('-m','scripts.production_acceptance','--mode',$Mode)
    foreach ($item in $Category) { $runnerArgs += @('--category',$item) }
    if ($LocalIntegration) { $runnerArgs += '--local-integration' }
    if ($NetworkAudits) { $runnerArgs += '--network-audits' }
    if ($PrivateDbCheck) { $runnerArgs += '--private-db-check' }
    if ($Credentials) { $runnerArgs += '--credentials' }
    if ($ConfirmProductionMutations) { $runnerArgs += '--confirm-production-mutations' }
    if ($ReportDir) { $runnerArgs += @('--report-dir',$ReportDir) }
    & .\.venv\Scripts\python.exe @runnerArgs
    exit $LASTEXITCODE
} finally { Pop-Location }
