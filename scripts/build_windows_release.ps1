param(
    [string]$Version = "0.3.2-beta",
    [string]$OutputDirectory = ""
)

Set-StrictMode -Version 2.0
$ErrorActionPreference = "Stop"

$projectRoot = Split-Path -Parent $PSScriptRoot
if (-not $OutputDirectory) {
    $OutputDirectory = Join-Path $projectRoot "dist"
}

$displayVersion = $Version -replace "-beta$", "-Beta-Test"
$packageName = "WebCash-$displayVersion"
$temporaryRoot = Join-Path ([IO.Path]::GetTempPath()) ("webcash-release-" + [Guid]::NewGuid().ToString("N"))
$sourceArchive = Join-Path $temporaryRoot "source.zip"
$stagingDirectory = Join-Path $temporaryRoot $packageName
$outputArchive = Join-Path $OutputDirectory "$packageName.zip"

try {
    New-Item -ItemType Directory -Path $temporaryRoot -Force | Out-Null
    New-Item -ItemType Directory -Path $stagingDirectory -Force | Out-Null
    New-Item -ItemType Directory -Path $OutputDirectory -Force | Out-Null

    & git -C $projectRoot archive --format=zip --output=$sourceArchive HEAD
    if ($LASTEXITCODE -ne 0) {
        throw "Não foi possível montar os arquivos rastreados pelo Git."
    }

    Expand-Archive -LiteralPath $sourceArchive -DestinationPath $stagingDirectory -Force
    & (Join-Path $stagingDirectory "scripts\validate_windows_package.ps1") -Root $stagingDirectory
    if ($LASTEXITCODE -ne 0) {
        throw "O pacote do Windows não passou pela validação."
    }

    if (Test-Path -LiteralPath $outputArchive) {
        Remove-Item -LiteralPath $outputArchive -Force
    }
    Compress-Archive -Path (Join-Path $stagingDirectory "*") -DestinationPath $outputArchive -CompressionLevel Optimal

    $hash = (Get-FileHash -LiteralPath $outputArchive -Algorithm SHA256).Hash
    Write-Host "Pacote criado: $outputArchive" -ForegroundColor Green
    Write-Host "SHA256: $hash"
} finally {
    if (Test-Path -LiteralPath $temporaryRoot) {
        Remove-Item -LiteralPath $temporaryRoot -Recurse -Force
    }
}
