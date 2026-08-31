param(
    [switch]$LauncherSelfTest,
    [switch]$PythonBootstrapSelfTest,
    [switch]$PythonDownloadSelfTest
)

$ErrorActionPreference = "Stop"
$utf8Encoding = New-Object System.Text.UTF8Encoding($false)
[Console]::InputEncoding = $utf8Encoding
[Console]::OutputEncoding = $utf8Encoding
$OutputEncoding = $utf8Encoding

$projectRoot = Split-Path -Parent $PSScriptRoot
$venvDirectory = Join-Path $projectRoot ".venv"
$venvPython = Join-Path $venvDirectory "Scripts\python.exe"
$requirementsFile = Join-Path $projectRoot "requirements.txt"
$requirementsMarker = Join-Path $venvDirectory ".webcash-requirements.sha256"
$appUrl = "http://127.0.0.1:8000/"

Set-Location -LiteralPath $projectRoot

function Write-Step {
    param([string]$Message)
    Write-Host "`n[WebCash] $Message" -ForegroundColor Cyan
}

function Test-PythonCandidate {
    param(
        [Parameter(Mandatory = $true)]
        [string]$Executable,
        [string[]]$Prefix = @()
    )

    if (-not (Test-Path -LiteralPath $Executable -PathType Leaf)) {
        return $null
    }

    try {
        $arguments = @($Prefix) + @(
            "-c",
            "import sys; raise SystemExit(0 if sys.version_info.major == 3 else 1)"
        )
        $null = & $Executable @arguments 2>$null
        if ($LASTEXITCODE -eq 0) {
            return [PSCustomObject]@{
                Executable = $Executable
                Prefix = @($Prefix)
            }
        }
    } catch {
        return $null
    }

    return $null
}

function Get-SystemPython {
    param([switch]$AllowMissing)

    $launcher = Get-Command "py.exe" -ErrorAction SilentlyContinue
    if ($launcher) {
        $candidate = Test-PythonCandidate -Executable $launcher.Source -Prefix @("-3")
        if ($candidate) {
            return $candidate
        }
    }

    $python = Get-Command "python.exe" -ErrorAction SilentlyContinue
    if ($python -and $python.Source -notlike "*WindowsApps*") {
        $candidate = Test-PythonCandidate -Executable $python.Source
        if ($candidate) {
            return $candidate
        }
    }

    $registryRoots = @(
        "HKCU:\Software\Python\PythonCore",
        "HKLM:\Software\Python\PythonCore",
        "HKLM:\Software\WOW6432Node\Python\PythonCore"
    )
    foreach ($registryRoot in $registryRoots) {
        $versionKeys = Get-ChildItem -LiteralPath $registryRoot -ErrorAction SilentlyContinue |
            Sort-Object PSChildName -Descending
        foreach ($versionKey in $versionKeys) {
            $installPathKey = Join-Path $versionKey.PSPath "InstallPath"
            $installPath = Get-Item -LiteralPath $installPathKey -ErrorAction SilentlyContinue
            if (-not $installPath) {
                continue
            }

            $executablePath = $installPath.GetValue("ExecutablePath")
            if (-not $executablePath) {
                $basePath = $installPath.GetValue("")
                if ($basePath) {
                    $executablePath = Join-Path $basePath "python.exe"
                }
            }

            if ($executablePath) {
                $candidate = Test-PythonCandidate -Executable $executablePath
                if ($candidate) {
                    return $candidate
                }
            }
        }
    }

    $searchRoots = @(
        (Join-Path $env:LOCALAPPDATA "Programs\Python"),
        $env:ProgramFiles,
        ${env:ProgramFiles(x86)}
    ) | Where-Object { $_ -and (Test-Path -LiteralPath $_ -PathType Container) }

    foreach ($searchRoot in $searchRoots) {
        $pythonDirectories = if ($searchRoot -like "*Programs\Python") {
            Get-ChildItem -LiteralPath $searchRoot -Directory -ErrorAction SilentlyContinue
        } else {
            Get-ChildItem -LiteralPath $searchRoot -Directory -Filter "Python*" -ErrorAction SilentlyContinue
        }

        foreach ($pythonDirectory in ($pythonDirectories | Sort-Object Name -Descending)) {
            $candidate = Test-PythonCandidate -Executable (Join-Path $pythonDirectory.FullName "python.exe")
            if ($candidate) {
                return $candidate
            }
        }
    }

    if ($AllowMissing) {
        return $null
    }

    throw "Python 3 não foi encontrado. O WebCash também não conseguiu concluir a instalação automática."
}

function Get-WingetInstallArguments {
    return @(
        "install",
        "--id", "Python.Python.3.14",
        "--exact",
        "--source", "winget",
        "--scope", "user",
        "--silent",
        "--accept-package-agreements",
        "--accept-source-agreements",
        "--disable-interactivity"
    )
}

function Get-OfficialPythonInstaller {
    $architecture = if ($env:PROCESSOR_ARCHITEW6432) {
        $env:PROCESSOR_ARCHITEW6432
    } else {
        $env:PROCESSOR_ARCHITECTURE
    }

    switch ($architecture.ToUpperInvariant()) {
        "ARM64" {
            return [PSCustomObject]@{
                Url = "https://www.python.org/ftp/python/3.14.7/python-3.14.7-arm64.exe"
                Sha256 = "9a3fe120cc81bc2cb099550f794d8356811f96a86c7f438519243c3485db928d"
                FileName = "python-3.14.7-arm64.exe"
            }
        }
        "X86" {
            return [PSCustomObject]@{
                Url = "https://www.python.org/ftp/python/3.14.7/python-3.14.7.exe"
                Sha256 = "097fc03d4ac2de66ee1d73a0c5d2d323b5c0f14923f7207686ce93149a80f0a6"
                FileName = "python-3.14.7.exe"
            }
        }
        default {
            return [PSCustomObject]@{
                Url = "https://www.python.org/ftp/python/3.14.7/python-3.14.7-amd64.exe"
                Sha256 = "9d9eb2709ef81bf5cd30db3c2096bdbc4ea10087c22e62f27d356b36f6ae9649"
                FileName = "python-3.14.7-amd64.exe"
            }
        }
    }
}

function Install-PythonWithWinget {
    $winget = Get-Command "winget.exe" -ErrorAction SilentlyContinue
    if (-not $winget) {
        return $false
    }

    Write-Step "Python não encontrado. Baixando a versão oficial pelo Windows"
    try {
        $arguments = Get-WingetInstallArguments
        & $winget.Source @arguments | Out-Host
    } catch {
        Write-Host "O instalador do Windows não concluiu. Tentando o download direto oficial." -ForegroundColor Yellow
        return $false
    }

    $installedPython = Get-SystemPython -AllowMissing
    if ($installedPython) {
        return $true
    }

    Write-Host "O instalador do Windows não deixou o Python disponível. Tentando o download direto oficial." -ForegroundColor Yellow
    return $false
}

function Install-PythonFromOfficialInstaller {
    param([switch]$DownloadOnly)

    $manifest = Get-OfficialPythonInstaller
    $temporaryDirectory = Join-Path ([System.IO.Path]::GetTempPath()) ("WebCash-Python-" + [Guid]::NewGuid().ToString("N"))
    $installerPath = Join-Path $temporaryDirectory $manifest.FileName

    New-Item -ItemType Directory -Path $temporaryDirectory -Force | Out-Null
    try {
        Write-Step "Baixando o Python oficial de python.org"
        [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
        Invoke-WebRequest -Uri $manifest.Url -OutFile $installerPath -UseBasicParsing

        $actualHash = (Get-FileHash -LiteralPath $installerPath -Algorithm SHA256).Hash.ToLowerInvariant()
        if ($actualHash -ne $manifest.Sha256) {
            throw "O instalador baixado não passou na verificação de integridade e não será executado."
        }

        $signature = Get-AuthenticodeSignature -LiteralPath $installerPath
        if ($signature.Status -ne "Valid" -or
            -not $signature.SignerCertificate -or
            $signature.SignerCertificate.Subject -notmatch "Python Software Foundation") {
            throw "A assinatura digital do instalador do Python não é válida. O arquivo não será executado."
        }

        if ($DownloadOnly) {
            Write-Output "WEBCASH_PYTHON_DOWNLOAD_SELF_TEST_OK"
            return
        }

        Write-Step "Instalando o Python somente para este usuário"
        $installerArguments = @(
            "/quiet",
            "InstallAllUsers=0",
            "PrependPath=0",
            "Include_launcher=1",
            "InstallLauncherAllUsers=0",
            "Include_test=0",
            "Include_doc=0",
            "Shortcuts=0"
        )
        $process = Start-Process -FilePath $installerPath -ArgumentList $installerArguments -Wait -PassThru -WindowStyle Hidden
        if ($process.ExitCode -ne 0) {
            throw "A instalação automática do Python terminou com o código $($process.ExitCode)."
        }
    } finally {
        if (Test-Path -LiteralPath $temporaryDirectory) {
            Remove-Item -LiteralPath $temporaryDirectory -Recurse -Force -ErrorAction SilentlyContinue
        }
    }
}

function Install-WebCashPython {
    if (Install-PythonWithWinget) {
        return
    }

    Install-PythonFromOfficialInstaller
}

function Get-OrInstallSystemPython {
    $python = Get-SystemPython -AllowMissing
    if ($python) {
        return $python
    }

    Install-WebCashPython
    $python = Get-SystemPython -AllowMissing
    if (-not $python) {
        throw "O Python foi instalado, mas o WebCash não conseguiu localizá-lo. Reinicie o Windows e tente novamente."
    }

    return $python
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

if ($LauncherSelfTest) {
    Write-Output "WEBCASH_LAUNCHER_SELF_TEST_OK"
    exit 0
}

if ($PythonBootstrapSelfTest) {
    $manifest = Get-OfficialPythonInstaller
    $wingetArguments = Get-WingetInstallArguments
    if ($manifest.Url -notlike "https://www.python.org/*" -or $manifest.Sha256 -notmatch "^[0-9a-f]{64}$") {
        throw "A configuração do instalador oficial do Python é inválida."
    }
    foreach ($requiredArgument in @("--exact", "--scope", "--silent", "--disable-interactivity")) {
        if ($wingetArguments -notcontains $requiredArgument) {
            throw "A configuração do instalador do Windows está incompleta: $requiredArgument"
        }
    }
    if ($wingetArguments -contains "--ignore-security-hash") {
        throw "A validação de segurança do instalador do Windows não pode ser ignorada."
    }

    $script:simulatedInstallCalled = $false
    function Get-SystemPython {
        param([switch]$AllowMissing)
        if ($script:simulatedInstallCalled) {
            return [PSCustomObject]@{
                Executable = "SIMULATED_PYTHON_AFTER_INSTALL"
                Prefix = @()
            }
        }
        return $null
    }
    function Install-WebCashPython {
        $script:simulatedInstallCalled = $true
    }
    $simulatedPython = Get-OrInstallSystemPython
    if (-not $script:simulatedInstallCalled -or
        $simulatedPython.Executable -ne "SIMULATED_PYTHON_AFTER_INSTALL") {
        throw "O fluxo sem Python não acionou e reencontrou a instalação simulada."
    }

    Write-Output "WEBCASH_PYTHON_BOOTSTRAP_SELF_TEST_OK"
    exit 0
}

if ($PythonDownloadSelfTest) {
    Install-PythonFromOfficialInstaller -DownloadOnly
    exit 0
}

Write-Host "==================================================" -ForegroundColor DarkCyan
Write-Host "         WebCash 0.4.5 Beta" -ForegroundColor White
Write-Host "==================================================" -ForegroundColor DarkCyan

Write-Step "Verificando o Python instalado"
$systemPython = Get-OrInstallSystemPython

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

Write-Step "Diagnosticando e preparando o ambiente com segurança"
& $venvPython -m app preflight --apply-safe --port 8000
$preflightExitCode = $LASTEXITCODE
if ($preflightExitCode -eq 10) {
    Write-Step "A mesma versão do aplicativo já está em execução. Abrindo no navegador."
    Start-Process $appUrl
    exit 0
}
if ($preflightExitCode -ne 0) {
    throw "O diagnóstico bloqueou a inicialização para proteger os dados. Execute '.\.venv\Scripts\python.exe -m app doctor' para ver os detalhes."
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
