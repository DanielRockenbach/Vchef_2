param(
    [string] $PythonApp = 'D:\Trabalho-Final-ML\VChef\.venv\Scripts\python.exe',
    [string] $PythonJ3 = 'D:\Vchef-ml-data\codex-i1-runtime\venv\Scripts\python.exe',
    [string] $PastaG2 = 'E:\ATITUS\4bi\ML\g2',
    [ValidateRange(1, 65535)] [int] $Porta = 5050
)
$ErrorActionPreference = 'Stop'
# Caminhos atualizados para usar arquivos locais no projeto
$modeloA3 = Join-Path $PSScriptRoot 'J3\mensagens\best.pt.zip'
$modeloF4 = Join-Path $PSScriptRoot 'J3\B6_2\nutrition5k_phase4_artifacts.zip'
foreach ($arquivo in @($PythonApp, $PythonJ3, $modeloA3, $modeloF4)) {
    if (-not (Test-Path -LiteralPath $arquivo -PathType Leaf)) { throw "Arquivo ausente: $arquivo" }
}
$env:VCHEF_J3_PYTHON = $PythonJ3
$env:VCHEF_J3_A3 = $modeloA3
$env:VCHEF_J3_F4 = $modeloF4
$env:VCHEF_DATABASE = Join-Path $PSScriptRoot '.local\vchef_j3.db'
$env:VCHEF_PORT = [string]$Porta
$env:VCHEF_DEMO_MODE = '1'
$env:PYTHONDONTWRITEBYTECODE = '1'
Push-Location -LiteralPath $PSScriptRoot
try {
    Write-Host "Abra http://127.0.0.1:$Porta/analise-nutricional e clique em Entrar."
    & $PythonApp -B (Join-Path $PSScriptRoot 'run.py')
    if ($LASTEXITCODE -ne 0) { throw "O V.Chef encerrou com código $LASTEXITCODE." }
} finally {
    Pop-Location
}
