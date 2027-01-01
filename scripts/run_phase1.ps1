param(
    [string]$Dataset = "auto",
    [ValidateRange(0, 10000000)][int]$MaxTrain = 200000,
    [switch]$IncludeStudy
)

$ErrorActionPreference = "Stop"
Set-Location (Split-Path -Parent $PSScriptRoot)

function Invoke-Docker {
    param([string[]]$Arguments)
    & docker @Arguments
    if ($LASTEXITCODE -ne 0) {
        throw "Docker a retourné le code $LASTEXITCODE. Étape interrompue."
    }
}

if (-not (Get-Command docker -ErrorAction SilentlyContinue)) {
    throw "Docker n'est pas installé ou accessible."
}
& docker info --format '{{.ServerVersion}}' 2>$null
if ($LASTEXITCODE -ne 0) {
    throw "Démarrer Docker Desktop et attendre que le moteur Linux soit opérationnel."
}

if ($Dataset -eq "auto") {
    $Candidates = @(Get-ChildItem -LiteralPath "data/raw" -File |
        Where-Object { $_.Name -match '\.(csv|csv\.gz|zip)$' })
    if ($Candidates.Count -ne 1) {
        throw "Placer exactement un CSV / CSV.GZ / ZIP entièrement téléchargé dans data/raw."
    }
}
else {
    if (-not (Test-Path -LiteralPath $Dataset -PathType Leaf)) {
        throw "Dataset introuvable : $Dataset"
    }
}

$Run = Get-Date -Format "yyyyMMdd-HHmmss"
$Output = "artifacts/$Run"
Write-Host "Exécution AEGIS-AI : $Output" -ForegroundColor Cyan
Invoke-Docker -Arguments @("compose", "build", "ml")
Invoke-Docker -Arguments @("compose", "run", "--rm", "--entrypoint", "python", "ml", "-m", "pytest", "-q")
Invoke-Docker -Arguments @("compose", "run", "--rm", "ml", "prepare", "--input", $Dataset, "--out", "$Output/prepared")
Invoke-Docker -Arguments @("compose", "run", "--rm", "ml", "eda", "--prepared", "$Output/prepared", "--out", "$Output/eda")
Invoke-Docker -Arguments @("compose", "run", "--rm", "ml", "benchmark", "--prepared", "$Output/prepared", "--out", "$Output/benchmark", "--max-train", "$MaxTrain")
if ($IncludeStudy) {
    Invoke-Docker -Arguments @("compose", "run", "--rm", "ml", "study", "--prepared", "$Output/prepared", "--out", "$Output/study", "--max-train", "10000")
}
Write-Host "Terminé. Vérifier les manifest.json et les figures PNG dans $Output." -ForegroundColor Green
