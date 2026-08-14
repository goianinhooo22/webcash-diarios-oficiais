param(
    [string]$Root = (Split-Path -Parent $PSScriptRoot)
)

Set-StrictMode -Version 2.0
$ErrorActionPreference = "Stop"

function Assert-PackageCondition {
    param(
        [Parameter(Mandatory = $true)]
        [bool]$Condition,
        [Parameter(Mandatory = $true)]
        [string]$Message
    )

    if (-not $Condition) {
        throw $Message
    }
}

$batchPath = Join-Path $Root "INICIAR WEBCASH.bat"
$powershellPath = Join-Path $Root "scripts\start_webcash.ps1"
$frontendPath = Join-Path $Root "frontend\index.html"

Assert-PackageCondition (Test-Path -LiteralPath $batchPath) "O iniciador do Windows não está no pacote."
Assert-PackageCondition (Test-Path -LiteralPath $powershellPath) "O preparador do Windows não está no pacote."
Assert-PackageCondition (Test-Path -LiteralPath $frontendPath) "A interface do WebCash não está no pacote."

$batchBytes = [IO.File]::ReadAllBytes($batchPath)
Assert-PackageCondition ($batchBytes.Length -gt 12) "O iniciador do Windows está vazio."

for ($index = 0; $index -lt $batchBytes.Length; $index++) {
    if ($batchBytes[$index] -eq 0x0A) {
        Assert-PackageCondition (
            $index -gt 0 -and $batchBytes[$index - 1] -eq 0x0D
        ) "O arquivo INICIAR WEBCASH.bat não está no formato de linhas do Windows (CRLF)."
    }
}

$powershellBytes = [IO.File]::ReadAllBytes($powershellPath)
Assert-PackageCondition (
    $powershellBytes.Length -gt 3 -and
    $powershellBytes[0] -eq 0xEF -and
    $powershellBytes[1] -eq 0xBB -and
    $powershellBytes[2] -eq 0xBF
) "O preparador do Windows precisa estar em UTF-8 com BOM para o Windows PowerShell 5.1."

$parseErrors = $null
$tokens = $null
[Management.Automation.Language.Parser]::ParseFile(
    $powershellPath,
    [ref]$tokens,
    [ref]$parseErrors
) | Out-Null
Assert-PackageCondition ($parseErrors.Count -eq 0) "O preparador do Windows contém erro de sintaxe."

$batchText = [IO.File]::ReadAllText($batchPath)
$powershellText = [IO.File]::ReadAllText($powershellPath)
$frontendText = [IO.File]::ReadAllText($frontendPath)

Assert-PackageCondition (
    $batchText.Contains("WindowsPowerShell\v1.0\powershell.exe")
) "O iniciador não usa o caminho seguro do PowerShell do Windows."
Assert-PackageCondition (
    $powershellText.Contains("python.org/ftp/python") -and
    $powershellText.Contains("Get-AuthenticodeSignature")
) "A instalação automática e verificada do Python não está configurada."
Assert-PackageCondition (
    $powershellText.Contains("CreateShortcut") -and
    $powershellText.Contains("WebCash.lnk")
) "A criação dos atalhos do WebCash não está configurada."
Assert-PackageCondition (
    -not $batchText.Contains("w.app/hlwnqp") -and
    -not $powershellText.Contains("w.app/hlwnqp")
) "O contato de suporte deve aparecer somente dentro da interface."
Assert-PackageCondition (
    $frontendText.Contains("https://w.app/hlwnqp")
) "O contato de suporte não foi encontrado na interface."

Write-Host "Pacote Windows validado com sucesso." -ForegroundColor Green
