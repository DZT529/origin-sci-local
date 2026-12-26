param(
    [switch]$CheckOnly,
    [switch]$Json
)
Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8

$RawRepoDir  = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '..')).Path
$DefaultMain = Join-Path $env:USERPROFILE '.config\magpie\library\skills\origin-sci-local'
$DirInfo     = [System.IO.DirectoryInfo]::new($RawRepoDir)
$LinkTarget  = $DirInfo.ResolveLinkTarget($true)
if ($LinkTarget) {
    $SourceRepo = $LinkTarget.FullName
} elseif (Test-Path -LiteralPath $DefaultMain) {
    $SourceRepo = (Resolve-Path -LiteralPath $DefaultMain).Path
} else {
    $SourceRepo = $RawRepoDir
}

$ClaudeDir  = Join-Path $env:USERPROFILE '.claude\skills'
$MirrorLink = Join-Path $ClaudeDir 'origin-sci-local'

function Emit-Result([bool]$Ok, [string]$Status, [string]$Detail, [string]$Backup = '') {
    if ($Json) {
        [ordered]@{
            ok          = $Ok
            status      = $Status
            source_repo = $SourceRepo
            mirror_path = $MirrorLink
            backup_path = $Backup
            detail      = $Detail
        } | ConvertTo-Json -Compress | Write-Output
    } else {
        $color = if ($Ok) { 'Green' } else { 'Yellow' }
        Write-Host "[$Status] $Detail" -ForegroundColor $color
    }
}

if (-not (Test-Path -LiteralPath $ClaudeDir)) {
    if ($CheckOnly) {
        Emit-Result $false 'JUNCTION_MISSING' "Claude skills directory missing: $ClaudeDir"
        exit 1
    }
    New-Item -ItemType Directory -Path $ClaudeDir -Force | Out-Null
}

if (Test-Path -LiteralPath $MirrorLink) {
    $mInfo = [System.IO.DirectoryInfo]::new($MirrorLink)
    $mTarget = $mInfo.ResolveLinkTarget($true)
    if ($mInfo.LinkType -eq 'Junction' -and $mTarget -and ($mTarget.FullName -ieq $SourceRepo)) {
        Emit-Result $true 'JUNCTION_OK' "$MirrorLink -> $SourceRepo"
        exit 0
    }
    if ($CheckOnly) {
        Emit-Result $false 'JUNCTION_DRIFT' "$MirrorLink is a separate copy (not a Junction to $SourceRepo). Run 'invoke_local.ps1 sync-junction' to link."
        exit 1
    }
    $stamp  = Get-Date -Format 'yyyyMMdd_HHmmss'
    $backup = Join-Path $env:TEMP "origin-sci-local_claude_backup_$stamp"
    Move-Item -LiteralPath $MirrorLink -Destination $backup -Force
    New-Item -ItemType Junction -Path $MirrorLink -Target $SourceRepo | Out-Null
    Emit-Result $true 'JUNCTION_CREATED' "Linked $MirrorLink -> $SourceRepo (previous copy backed up to $backup)" $backup
    exit 0
}

if ($CheckOnly) {
    Emit-Result $false 'JUNCTION_MISSING' "$MirrorLink does not exist. Run 'invoke_local.ps1 sync-junction' to create it."
    exit 1
}

New-Item -ItemType Junction -Path $MirrorLink -Target $SourceRepo | Out-Null
Emit-Result $true 'JUNCTION_CREATED' "Linked $MirrorLink -> $SourceRepo"
exit 0
