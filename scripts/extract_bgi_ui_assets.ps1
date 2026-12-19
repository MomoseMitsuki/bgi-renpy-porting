<#
.SYNOPSIS
Extract a BGI UI archive and convert extensionless BGI images to lossless PNG.

.DESCRIPTION
GARbro extracts the whole archive without requesting PNG conversion up front.
That is important: some BGI image entries have no filename extension and are not
reliably recognised during archive extraction. The script then renames only those
extensionless files to .bgi and invokes Image.Convert.exe with -t PNG.

The .bgi files are retained beside their PNGs for later inspection. Use a fresh
output directory, or pass -OverwriteBgi when deliberately refreshing an old run.

.EXAMPLE
.\extract_bgi_ui_assets.ps1 `
  -Garbro 'C:\APP-tool\GARbro-Mod-1.0.1.2\GARbro.Console.exe' `
  -ImageConvert 'C:\APP-tool\GARbro-Mod-1.0.1.2\Image.Convert.exe' `
  -Arc 'C:\APP-game\Game\sysgrp.arc' `
  -Out 'C:\APP-game\Game\sysgrpui_png'
#>

[CmdletBinding()]
param(
    [Parameter(Mandatory)]
    [ValidateNotNullOrEmpty()]
    [string]$Garbro,

    [Parameter(Mandatory)]
    [ValidateNotNullOrEmpty()]
    [string]$ImageConvert,

    [Parameter(Mandatory)]
    [ValidateNotNullOrEmpty()]
    [string]$Arc,

    [Parameter(Mandatory)]
    [ValidateNotNullOrEmpty()]
    [string]$Out,

    [switch]$OverwriteBgi
)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

foreach ($inputPath in @($Garbro, $ImageConvert, $Arc)) {
    if (!(Test-Path -LiteralPath $inputPath -PathType Leaf)) {
        throw "File not found: $inputPath"
    }
}

New-Item -ItemType Directory -Force -Path $Out | Out-Null
$outPath = (Resolve-Path -LiteralPath $Out).Path

Push-Location $outPath
try {
    # Do not add '-c PNG': extensionless BGI entries need explicit identification.
    & $Garbro -x $Arc
    if ($LASTEXITCODE -ne 0) {
        throw "GARbro extraction failed with exit code $LASTEXITCODE"
    }

    $rawFiles = @(Get-ChildItem -LiteralPath $outPath -File -Recurse |
        Where-Object { $_.Extension -eq '' })
    $converted = 0
    $failed = 0

    foreach ($raw in $rawFiles) {
        $bgi = "$($raw.FullName).bgi"
        if (Test-Path -LiteralPath $bgi) {
            if (!$OverwriteBgi) {
                throw "Existing BGI would be overwritten: $bgi. Use a fresh output directory or -OverwriteBgi."
            }
            Remove-Item -LiteralPath $bgi -Force
        }

        Rename-Item -LiteralPath $raw.FullName -NewName "$($raw.Name).bgi"

        Push-Location $raw.DirectoryName
        try {
            & $ImageConvert -t PNG $bgi
            if ($LASTEXITCODE -ne 0) {
                $failed++
                Write-Warning "PNG conversion failed: $($raw.Name)"
            }
            else {
                $converted++
            }
        }
        finally {
            Pop-Location
        }
    }

    Write-Host "Completed: $converted converted, $failed failed. PNG and retained .bgi files: $outPath"
}
finally {
    Pop-Location
}
