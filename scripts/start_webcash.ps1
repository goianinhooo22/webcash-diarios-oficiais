param(
    [switch]$LauncherSelfTest
)

$ErrorActionPreference = "Stop"

if ($LauncherSelfTest) {
    Write-Output "WEBCASH_LAUNCHER_SELF_TEST_OK"
    exit 0
}

$projectRoot = Split-Path -Parent $PSScriptRoot
$venvDirectory = Join-Path $projectRoot ".venv"
$venvPython = Join-Path $venvDirectory "Scripts\python.exe"
$requirementsFile = Join-Path $projectRoot "requirements.txt"
$requirementsMarker = Join-Path $venvDirectory ".webcash-requirements.sha256"
$environmentFile = Join-Path $projectRoot ".env"
$environmentExample = Join-Path $projectRoot ".env.example"
$appUrl = "http://127.0.0.1:8000/"
$healthUrl = "http://127.0.0.1:8000/api/health"

Set-Location -LiteralPath $projectRoot

function Write-Step {
    param([string]$Message)
    Write-Host "`n[WebCash] $Message" -ForegroundColor Cyan
}

function Get-SystemPython {
    $launcher = Get-Command "py.exe" -ErrorAction SilentlyContinue
    if ($launcher) {
        return [PSCustomObject]@{
            Executable = $launcher.Source
            Prefix = @("-3")
        }
    }

    $python = Get-Command "python.exe" -ErrorAction SilentlyContinue
    if ($python -and $python.Source -notlike "*WindowsApps*") {
        return [PSCustomObject]@{
            Executable = $python.Source
            Prefix = @()
        }
    }

    $localPrograms = Join-Path $env:LOCALAPPDATA "Programs\Python"
    $installedPython = Get-ChildItem -Path $localPrograms -Filter "python.exe" -File -Recurse -ErrorAction SilentlyContinue |
        Where-Object { $_.FullName -match "Python\d+\\python\.exe$" } |
        Sort-Object FullName -Descending |
        Select-Object -First 1

    if ($installedPython) {
        return [PSCustomObject]@{
            Executable = $installedPython.FullName
            Prefix = @()
        }
    }

    throw "Python 3 não foi encontrado. Instale o Python pelo site python.org e execute este arquivo novamente."
}

function Invoke-SystemPython {
    param(
        [Parameter(Mandatory = $true)]
        [object]$Python,
        [Parameter(Mandatory = $true)]
        [string[]]$Arguments
    )

    $allArguments = @($Python.Prefix) + $Arguments
    & $Python.Executable @allArguments
    if ($LASTEXITCODE -ne 0) {
        throw "O Python não conseguiu concluir a preparação do aplicativo."
    }
}

Write-Host "==================================================" -ForegroundColor DarkCyan
Write-Host "         WebCash 0.4.1 Beta" -ForegroundColor White
Write-Host "==================================================" -ForegroundColor DarkCyan

try {
    $existing = Invoke-WebRequest -Uri $healthUrl -UseBasicParsing -TimeoutSec 2
    if ($existing.StatusCode -eq 200) {
        Write-Step "O aplicativo já está em execução. Abrindo no navegador."
        Start-Process $appUrl
        exit 0
    }
} catch {
    # Nenhuma instância local ativa; a inicialização continua normalmente.
}

Write-Step "Verificando o Python instalado"
$systemPython = Get-SystemPython

if (-not (Test-Path -LiteralPath $venvPython)) {
    Write-Step "Criando o ambiente isolado do aplicativo"
    Invoke-SystemPython -Python $systemPython -Arguments @("-m", "venv", $venvDirectory)
}

$venvReady = $false
try {
    & $venvPython --version
    $venvReady = $LASTEXITCODE -eq 0
} catch {
    $venvReady = $false
}

if (-not $venvReady) {
    Write-Step "Reparando o ambiente isolado"
    Invoke-SystemPython -Python $systemPython -Arguments @("-m", "venv", "--upgrade", $venvDirectory)
    & $venvPython --version
    if ($LASTEXITCODE -ne 0) {
        throw "Não foi possível criar o ambiente isolado do aplicativo."
    }
}

$requirementsHash = (Get-FileHash -LiteralPath $requirementsFile -Algorithm SHA256).Hash
$installedHash = if (Test-Path -LiteralPath $requirementsMarker) {
    (Get-Content -Raw -LiteralPath $requirementsMarker).Trim()
} else {
    ""
}

$dependenciesAvailable = $false
if ($installedHash -eq $requirementsHash) {
    & $venvPython -c "import fastapi, sqlalchemy, uvicorn"
    $dependenciesAvailable = $LASTEXITCODE -eq 0
}

if (-not $dependenciesAvailable) {
    Write-Step "Baixando e atualizando as dependências necessárias"
    & $venvPython -m pip install --disable-pip-version-check -r $requirementsFile
    if ($LASTEXITCODE -ne 0) {
        throw "Não foi possível baixar as dependências. Verifique a conexão com a internet."
    }
    Set-Content -LiteralPath $requirementsMarker -Value $requirementsHash -Encoding ASCII
} else {
    Write-Step "As dependências já estão prontas"
}

Write-Step "Preparando o banco de dados local"
if (-not (Test-Path -LiteralPath $environmentFile)) {
    Copy-Item -LiteralPath $environmentExample -Destination $environmentFile
}
& $venvPython (Join-Path $projectRoot "scripts\init_db.py")
if ($LASTEXITCODE -ne 0) {
    throw "Não foi possível preparar o banco de dados local."
}

Write-Step "Iniciando o aplicativo"
Write-Host "O navegador será aberto automaticamente em $appUrl" -ForegroundColor Green
Write-Host "Para encerrar, pressione Ctrl+C ou feche esta janela." -ForegroundColor Yellow

$browserJob = Start-Job -ScriptBlock {
    param([string]$Url)
    Start-Sleep -Seconds 2
    Start-Process $Url
} -ArgumentList $appUrl

try {
    & $venvPython -m uvicorn app.main:app --host 127.0.0.1 --port 8000
    if ($LASTEXITCODE -ne 0) {
        throw "O servidor local foi encerrado com erro."
    }
} finally {
    if ($browserJob) {
        Stop-Job -Job $browserJob -ErrorAction SilentlyContinue
        Remove-Job -Job $browserJob -Force -ErrorAction SilentlyContinue
    }
}
