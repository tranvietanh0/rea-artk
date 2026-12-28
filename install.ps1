# Install or update rea-artk into an omp/Claude-style agent directory.
# Usage:
#   .\install.ps1 [-Dest "$HOME\.omp\agent"] [-Source DIR] [-DryRun]
#   irm https://raw.githubusercontent.com/tranvietanh0/rea-artk/main/install.ps1 | iex
[CmdletBinding()]
param(
    [string]$Dest = $env:OMP_AGENT_DIR,
    [string]$Source = "",
    [switch]$DryRun
)

$ErrorActionPreference = "Stop"
$ProgressPreference = "SilentlyContinue"
$Repo = "tranvietanh0/rea-artk"

if ([string]::IsNullOrWhiteSpace($Dest)) {
    $Dest = Join-Path $HOME ".omp\agent"
}

$zipUrl = "https://github.com/$Repo/releases/latest/download/rea-artk.zip"
$temp = $null
$scriptDir = $null
if (Get-Variable -Name PSScriptRoot -ErrorAction SilentlyContinue) {
    $scriptDir = $PSScriptRoot
}

try {
    $srcRoot = $null
    if (-not [string]::IsNullOrWhiteSpace($Source)) {
        $srcRoot = (Resolve-Path -LiteralPath $Source).Path
    }
    elseif (-not [string]::IsNullOrWhiteSpace($scriptDir) -and
            (Test-Path -LiteralPath (Join-Path $scriptDir "skills")) -and
            (Test-Path -LiteralPath (Join-Path $scriptDir "redteam-toolkit")) -and
            (Test-Path -LiteralPath (Join-Path $scriptDir "rules"))) {
        $srcRoot = $scriptDir
    }
    else {
        $tempBase = $null
        try {
            $tempBase = [System.IO.Path]::GetTempPath()
        }
        catch {
            $tempBase = $null
        }
        if ([string]::IsNullOrWhiteSpace($tempBase)) {
            foreach ($candidate in @($env:TMP, $env:TEMP, $HOME)) {
                if (-not [string]::IsNullOrWhiteSpace($candidate)) {
                    $tempBase = $candidate
                    break
                }
            }
        }
        if ([string]::IsNullOrWhiteSpace($tempBase)) {
            throw "cannot determine a temporary directory; set TEMP and retry"
        }
        $temp = Join-Path $tempBase ("rea-artk-" + [guid]::NewGuid().ToString("N"))
        New-Item -ItemType Directory -Path $temp | Out-Null
        $zip = Join-Path $temp "rea-artk.zip"
        Write-Host "Downloading $zipUrl"
        Invoke-WebRequest -Uri $zipUrl -OutFile $zip -UseBasicParsing
        Expand-Archive -LiteralPath $zip -DestinationPath $temp -Force
        $srcRoot = Join-Path $temp "rea-artk"
    }

    if ([string]::IsNullOrWhiteSpace($srcRoot) -or -not (Test-Path -LiteralPath $srcRoot)) {
        throw "source directory not found: $srcRoot"
    }
    foreach ($dir in @("skills", "redteam-toolkit", "rules")) {
        if (-not (Test-Path -LiteralPath (Join-Path $srcRoot $dir))) {
            throw "missing required directory: $(Join-Path $srcRoot $dir)"
        }
    }
    $masterSkill = Join-Path $srcRoot "skills\artk-master-assessment\SKILL.md"
    if (-not (Test-Path -LiteralPath $masterSkill)) {
        throw "source is missing artk-master-assessment"
    }

    if ($DryRun) {
        Write-Host "[dry-run] source: $srcRoot"
        Write-Host "[dry-run] destination: $Dest"
        Write-Host "[dry-run] would install skills/, redteam-toolkit/ and rules/"
        return
    }

    $destSkills = Join-Path $Dest "skills"
    $destToolkit = Join-Path $Dest "redteam-toolkit"
    $destRules = Join-Path $Dest "rules"
    New-Item -ItemType Directory -Force -Path $destSkills, $destToolkit, $destRules | Out-Null

    Copy-Item -Path (Join-Path $srcRoot "skills\*") -Destination $destSkills -Recurse -Force
    Copy-Item -Path (Join-Path $srcRoot "redteam-toolkit\*") -Destination $destToolkit -Recurse -Force
    Copy-Item -Path (Join-Path $srcRoot "rules\*") -Destination $destRules -Recurse -Force

    $skillCount = (Get-ChildItem -LiteralPath $destSkills -Directory).Count
    Write-Host "Installed rea-artk into $Dest"
    Write-Host "Skills available: $skillCount"
    Write-Host "Next: configure the REA MCP server (rea / npm rea-agents) in $(Join-Path $Dest 'mcp.json') if needed, then invoke artk-master-assessment."
}
finally {
    if ($temp -and (Test-Path -LiteralPath $temp)) {
        Remove-Item -LiteralPath $temp -Recurse -Force -ErrorAction SilentlyContinue
    }
}
