# Ejecutar desde la copia local del repositorio en Windows 11.
$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
function Invoke-BrokerStep {
    param([string]$Program, [string[]]$Parameters)
    & $Program @Parameters
    if ($LASTEXITCODE -ne 0) { throw "Error ejecutando $Program" }
}
Invoke-BrokerStep 'py' @('-3.12', '-m', 'venv', '.venv')
$Python = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
Invoke-BrokerStep $Python @('-m', 'pip', 'install', '-r', 'requirements.txt')
Invoke-BrokerStep 'npm.cmd' @('--prefix', 'frontend', 'ci')
Invoke-BrokerStep 'npm.cmd' @('--prefix', 'frontend', 'run', 'build')
Invoke-BrokerStep $Python @('-m', 'backend.store')
Write-Output 'Listo. Consulte docs/manuales/version-1.md para configurar el acceso y arrancar.'
