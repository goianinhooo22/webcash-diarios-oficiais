param(
    [switch]$SetupOnly,
    [switch]$NoShortcut,
    [switch]$ForceSetup
)

Set-StrictMode -Version 2.0
$ErrorActionPreference = "Stop"
$ProgressPreference = "SilentlyContinue"

$projectRoot = Split-Path -Parent $PSScriptRoot
$venvDirectory = Join-Path $projectRoot ".venv"
$venvPython = Join-Path $venvDirectory "Scripts\python.exe"
$requirementsFile = Join-Path $projectRoot "requirements.txt"
$requirementsMarker = Join-Path $venvDirectory ".webcash-requirements.sha256"
$environmentFile = Join-Path $projectRoot ".env"
$environmentExample = Join-Path $projectRoot ".env.example"
$appUrl = "http://127.0.0.1:8000/"
$healthUrl = "http://127.0.0.1:8000/api/health"
$powershellExecutable = Join-Path $env:SystemRoot "System32\WindowsPowerShell\v1.0\powershell.exe"
$managedRoot = Join-Path $env:LOCALAPPDATA "WebCash"
$managedRuntimeDirectory = Join-Path $managedRoot "runtime"
$managedPythonDirectory = Join-Path $managedRuntimeDirectory "python-3.12"
$managedPythonExecutable = Join-Path $managedPythonDirectory "python.exe"
$downloadDirectory = Join-Path $managedRoot "downloads"
$logDirectory = Join-Path $managedRoot "logs"
$startupLog = Join-Path $logDirectory "inicializacao.log"
$pythonVersion = "3.12.10"
$bootstrapMutex = $null
$bootstrapMutexAcquired = $false
$browserJob = $null

Set-Location -LiteralPath $projectRoot
New-Item -ItemType Directory -Path $logDirectory -Force | Out-Null

function Write-Log {
    param([string]$Message)

    try {
        $line = "{0} {1}{2}" -f (Get-Date -Format "yyyy-MM-dd HH:mm:ss"), $Message, [Environment]::NewLine
        [IO.File]::AppendAllText($startupLog, $line, [Text.UTF8Encoding]::new($false))
    } catch {
        # O registro técnico ajuda no diagnóstico, mas nunca deve impedir a abertura.
    }
}

function Write-Step {
    param([string]$Message)

    Write-Host "`n[WebCash] $Message" -ForegroundColor Cyan
    Write-Log $Message
}

function New-PythonCommand {
    param(
        [Parameter(Mandatory = $true)]
        [string]$Executable,
        [string[]]$Prefix = @()
    )

    return [PSCustomObject]@{
        Executable = $Executable
        Prefix = @($Prefix)
    }
}

function Test-PythonCommand {
    param(
        [Parameter(Mandatory = $true)]
        [object]$Python
    )

    try {
        $arguments = @($Python.Prefix) + @(
            "-c",
            "import sys; raise SystemExit(0 if (3, 10) <= sys.version_info[:2] < (3, 14) else 1)"
        )
        & $Python.Executable @arguments *> $null
        return $LASTEXITCODE -eq 0
    } catch {
        return $false
    }
}

function Get-AvailablePython {
    $candidates = New-Object System.Collections.Generic.List[object]

    if (Test-Path -LiteralPath $managedPythonExecutable) {
        $candidates.Add((New-PythonCommand -Executable $managedPythonExecutable))
    }

    $launcher = Get-Command "py.exe" -ErrorAction SilentlyContinue
    if ($launcher) {
        foreach ($versionPrefix in @("-3.13", "-3.12", "-3.11", "-3.10")) {
            $candidates.Add((New-PythonCommand -Executable $launcher.Source -Prefix @($versionPrefix)))
        }
    }

    $python = Get-Command "python.exe" -ErrorAction SilentlyContinue
    if ($python -and $python.Source -notlike "*WindowsApps*") {
        $candidates.Add((New-PythonCommand -Executable $python.Source))
    }

    $localPrograms = Join-Path $env:LOCALAPPDATA "Programs\Python"
    if (Test-Path -LiteralPath $localPrograms) {
        Get-ChildItem -LiteralPath $localPrograms -Directory -ErrorAction SilentlyContinue |
            Sort-Object Name -Descending |
            ForEach-Object {
                $candidateExecutable = Join-Path $_.FullName "python.exe"
                if (Test-Path -LiteralPath $candidateExecutable) {
                    $candidates.Add((New-PythonCommand -Executable $candidateExecutable))
                }
            }
    }

    $seen = @{}
    foreach ($candidate in $candidates) {
        $key = "{0}|{1}" -f $candidate.Executable, ($candidate.Prefix -join " ")
        if ($seen.ContainsKey($key)) {
            continue
        }
        $seen[$key] = $true

        if (Test-PythonCommand -Python $candidate) {
            return $candidate
        }
    }

    return $null
}

function Get-PythonInstallerDetails {
    $architecture = if ($env:PROCESSOR_ARCHITEW6432) {
        $env:PROCESSOR_ARCHITEW6432
    } else {
        $env:PROCESSOR_ARCHITECTURE
    }

    switch ($architecture.ToUpperInvariant()) {
        "AMD64" {
            $fileName = "python-$pythonVersion-amd64.exe"
        }
        "ARM64" {
            $fileName = "python-$pythonVersion-arm64.exe"
        }
        "X86" {
            $fileName = "python-$pythonVersion.exe"
        }
        default {
            throw "Este tipo de Windows ($architecture) ainda não é compatível com o instalador automático."
        }
    }

    return [PSCustomObject]@{
        FileName = $fileName
        Url = "https://www.python.org/ftp/python/$pythonVersion/$fileName"
    }
}

function Test-PythonInstallerSignature {
    param(
        [Parameter(Mandatory = $true)]
        [string]$InstallerPath
    )

    $signature = Get-AuthenticodeSignature -FilePath $InstallerPath
    if ($signature.Status.ToString() -ne "Valid") {
        return $false
    }

    return $signature.SignerCertificate -and
        $signature.SignerCertificate.Subject -match "Python Software Foundation"
}

function Install-ManagedPython {
    Write-Step "O Python não foi encontrado. Baixando o componente oficial necessário"
    Write-Host "Esse download acontece somente na primeira preparação e pode levar alguns minutos."

    New-Item -ItemType Directory -Path $downloadDirectory -Force | Out-Null
    New-Item -ItemType Directory -Path $managedRuntimeDirectory -Force | Out-Null

    $installerDetails = Get-PythonInstallerDetails
    $installerPath = Join-Path $downloadDirectory $installerDetails.FileName

    if (Test-Path -LiteralPath $installerPath) {
        if (-not (Test-PythonInstallerSignature -InstallerPath $installerPath)) {
            Remove-Item -LiteralPath $installerPath -Force
        }
    }

    if (-not (Test-Path -LiteralPath $installerPath)) {
        try {
            [Net.ServicePointManager]::SecurityProtocol =
                [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12
            Invoke-WebRequest -Uri $installerDetails.Url -OutFile $installerPath -UseBasicParsing
        } catch {
            throw "Não foi possível baixar o Python oficial. Verifique a internet e tente novamente."
        }
    }

    if (-not (Test-PythonInstallerSignature -InstallerPath $installerPath)) {
        Remove-Item -LiteralPath $installerPath -Force -ErrorAction SilentlyContinue
        throw "O instalador do Python não passou pela verificação de segurança e não foi executado."
    }

    Write-Step "Instalando o Python somente para este usuário"
    $installArguments = @(
        "/quiet",
        "InstallAllUsers=0",
        "TargetDir=`"$managedPythonDirectory`"",
        "Include_launcher=0",
        "Include_test=0",
        "Include_doc=0",
        "Include_tcltk=0",
        "Include_pip=1",
        "Include_exe=1",
        "Include_lib=1",
        "Include_dev=1",
        "AssociateFiles=0",
        "Shortcuts=0",
        "PrependPath=0"
    )
    $installerProcess = Start-Process -FilePath $installerPath -ArgumentList $installArguments -Wait -PassThru
    if ($installerProcess.ExitCode -notin @(0, 3010)) {
        throw "O instalador do Python terminou com o código $($installerProcess.ExitCode)."
    }

    Remove-Item -LiteralPath $installerPath -Force -ErrorAction SilentlyContinue

    $managedPython = New-PythonCommand -Executable $managedPythonExecutable
    if (-not (Test-PythonCommand -Python $managedPython)) {
        throw "O Python foi baixado, mas não ficou pronto para uso."
    }

    Write-Step "Python preparado com sucesso"
    return $managedPython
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

function New-WebCashShortcut {
    param(
        [Parameter(Mandatory = $true)]
        [string]$ShortcutPath
    )

    $shortcutDirectory = Split-Path -Parent $ShortcutPath
    New-Item -ItemType Directory -Path $shortcutDirectory -Force | Out-Null

    $shell = New-Object -ComObject WScript.Shell
    $shortcut = $shell.CreateShortcut($ShortcutPath)
    $shortcut.TargetPath = $powershellExecutable
    $shortcut.Arguments = "-NoLogo -NoProfile -ExecutionPolicy Bypass -File `"$PSCommandPath`""
    $shortcut.WorkingDirectory = $projectRoot
    $shortcut.WindowStyle = 1
    $shortcut.Description = "Abrir o WebCash"
    $shortcut.IconLocation = "$env:SystemRoot\System32\shell32.dll,14"
    $shortcut.Save()
}

function Install-WebCashShortcuts {
    $desktopDirectory = [Environment]::GetFolderPath("Desktop")
    $programsDirectory = [Environment]::GetFolderPath("Programs")

    if ($desktopDirectory) {
        New-WebCashShortcut -ShortcutPath (Join-Path $desktopDirectory "WebCash.lnk")
    }
    if ($programsDirectory) {
        New-WebCashShortcut -ShortcutPath (Join-Path $programsDirectory "WebCash.lnk")
    }

    Write-Step "Atalho do WebCash pronto na Área de Trabalho e no menu Iniciar"
    Write-Host "Para fixar na barra de tarefas, clique com o botão direito no atalho WebCash e escolha 'Fixar na barra de tarefas'." -ForegroundColor Green
}

function Test-WebCashRunning {
    try {
        $existing = Invoke-WebRequest -Uri $healthUrl -UseBasicParsing -TimeoutSec 2
        return $existing.StatusCode -eq 200
    } catch {
        return $false
    }
}

function Enter-BootstrapLock {
    $script:bootstrapMutex = New-Object Threading.Mutex($false, "Local\WebCashBootstrap")
    try {
        $script:bootstrapMutexAcquired = $script:bootstrapMutex.WaitOne([TimeSpan]::FromMinutes(20))
    } catch [Threading.AbandonedMutexException] {
        $script:bootstrapMutexAcquired = $true
    }

    if (-not $script:bootstrapMutexAcquired) {
        throw "Outra preparação do WebCash ainda está em andamento. Aguarde alguns minutos e tente novamente."
    }
}

function Exit-BootstrapLock {
    if ($script:bootstrapMutex) {
        if ($script:bootstrapMutexAcquired) {
            $script:bootstrapMutex.ReleaseMutex()
        }
        $script:bootstrapMutex.Dispose()
    }
}

function Invoke-WebCashSetup {
    Write-Step "Verificando tudo o que o aplicativo precisa"
    $systemPython = Get-AvailablePython
    if (-not $systemPython) {
        $systemPython = Install-ManagedPython
    }

    if (-not (Test-Path -LiteralPath $venvPython)) {
        Write-Step "Criando o ambiente isolado do aplicativo"
        Invoke-SystemPython -Python $systemPython -Arguments @("-m", "venv", $venvDirectory)
    }

    $venvReady = $false
    try {
        & $venvPython --version *> $null
        $venvReady = $LASTEXITCODE -eq 0
    } catch {
        $venvReady = $false
    }

    if (-not $venvReady) {
        Write-Step "Reparando o ambiente isolado"
        Invoke-SystemPython -Python $systemPython -Arguments @("-m", "venv", "--upgrade", $venvDirectory)
        & $venvPython --version *> $null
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
        & $venvPython -c "import fastapi, sqlalchemy, uvicorn, requests, fitz" *> $null
        $dependenciesAvailable = $LASTEXITCODE -eq 0
    }

    if (-not $dependenciesAvailable) {
        Write-Step "Baixando e atualizando todas as dependências necessárias"
        & $venvPython -m pip install --disable-pip-version-check --prefer-binary --retries 3 --timeout 60 -r $requirementsFile
        if ($LASTEXITCODE -ne 0) {
            throw "Não foi possível baixar as dependências. Verifique a conexão com a internet."
        }
        Set-Content -LiteralPath $requirementsMarker -Value $requirementsHash -Encoding ASCII
    } else {
        Write-Step "Todos os componentes já estão prontos"
    }

    Write-Step "Preparando o banco de dados local"
    if (-not (Test-Path -LiteralPath $environmentFile)) {
        Copy-Item -LiteralPath $environmentExample -Destination $environmentFile
    }
    & $venvPython (Join-Path $projectRoot "scripts\init_db.py")
    if ($LASTEXITCODE -ne 0) {
        throw "Não foi possível preparar o banco de dados local."
    }

    if (-not $NoShortcut) {
        Install-WebCashShortcuts
    }
}

Write-Host "==================================================" -ForegroundColor DarkCyan
Write-Host "         WebCash 0.3.2 Beta Test" -ForegroundColor White
Write-Host "==================================================" -ForegroundColor DarkCyan

try {
    if (-not $ForceSetup -and (Test-WebCashRunning)) {
        if (-not $NoShortcut) {
            Install-WebCashShortcuts
        }
        if (-not $SetupOnly) {
            Write-Step "O aplicativo já está em execução. Abrindo no navegador"
            Start-Process $appUrl
        }
        exit 0
    }

    Enter-BootstrapLock
    Invoke-WebCashSetup

    if ($SetupOnly) {
        Write-Step "Preparação concluída com sucesso"
        exit 0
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
} catch {
    Write-Log ("ERRO: " + $_.Exception.Message)
    Write-Host "`n[WebCash] Não foi possível concluir a inicialização." -ForegroundColor Red
    Write-Host $_.Exception.Message -ForegroundColor Red
    Write-Host "Registro técnico: $startupLog" -ForegroundColor DarkGray
    exit 1
} finally {
    Exit-BootstrapLock
}
