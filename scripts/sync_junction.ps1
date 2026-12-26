param(
    [switch]$CheckOnly,
    [switch]$Json,
    [switch]$AllAgents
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

function Sync-OneMirror([string]$ParentDir, [string]$AgentLabel) {
    $link = Join-Path $ParentDir 'origin-sci-local'
    if (-not (Test-Path -LiteralPath $ParentDir)) {
        if ($CheckOnly) {
            return [ordered]@{ agent = $AgentLabel; ok = $false; state = 'PARENT_MISSING'; mirror_path = $link; backup_path = ''; detail = "Skills directory missing: $ParentDir" }
        }
        New-Item -ItemType Directory -Path $ParentDir -Force | Out-Null
    }
    if (Test-Path -LiteralPath $link) {
        $mInfo = [System.IO.DirectoryInfo]::new($link)
        $mTarget = $mInfo.ResolveLinkTarget($true)
        if ($mInfo.LinkType -eq 'Junction' -and $mTarget -and ($mTarget.FullName -ieq $SourceRepo)) {
            return [ordered]@{ agent = $AgentLabel; ok = $true; state = 'JUNCTION_OK'; mirror_path = $link; backup_path = ''; detail = "$link -> $SourceRepo" }
        }
        if ($mInfo.FullName -ieq $SourceRepo) {
            return [ordered]@{ agent = $AgentLabel; ok = $true; state = 'SOURCE_SELF'; mirror_path = $link; backup_path = ''; detail = "$link is the canonical source repo" }
        }
        if ($CheckOnly) {
            return [ordered]@{ agent = $AgentLabel; ok = $false; state = 'JUNCTION_DRIFT'; mirror_path = $link; backup_path = ''; detail = "$link is a separate copy (not a Junction to $SourceRepo)" }
        }
        $stamp  = Get-Date -Format 'yyyyMMdd_HHmmss'
        $backup = Join-Path $env:TEMP "origin-sci-local_${AgentLabel}_backup_$stamp"
        Move-Item -LiteralPath $link -Destination $backup -Force
        New-Item -ItemType Junction -Path $link -Target $SourceRepo | Out-Null
        return [ordered]@{ agent = $AgentLabel; ok = $true; state = 'JUNCTION_CREATED'; mirror_path = $link; backup_path = $backup; detail = "Linked $link -> $SourceRepo (backed up old copy to $backup)" }
    }
    if ($CheckOnly) {
        return [ordered]@{ agent = $AgentLabel; ok = $false; state = 'JUNCTION_MISSING'; mirror_path = $link; backup_path = ''; detail = "$link does not exist" }
    }
    New-Item -ItemType Junction -Path $link -Target $SourceRepo | Out-Null
    return [ordered]@{ agent = $AgentLabel; ok = $true; state = 'JUNCTION_CREATED'; mirror_path = $link; backup_path = ''; detail = "Linked $link -> $SourceRepo" }
}

if ($AllAgents) {
    $targets = @(
        @{ label = 'claude'; dir = (Join-Path $env:USERPROFILE '.claude\skills') },
        @{ label = 'codex';  dir = (Join-Path $env:USERPROFILE '.codex\skills') },
        @{ label = 'agents'; dir = (Join-Path $env:USERPROFILE '.agents\skills') },
        @{ label = 'gemini'; dir = (Join-Path $env:USERPROFILE '.gemini\config\skills') }
    ) | Where-Object { Test-Path -LiteralPath (Split-Path -Parent $_.dir) }
    $results = @()
    foreach ($t in $targets) {
        $r = Sync-OneMirror $t.dir $t.label
        if (-not $Json) { [Console]::Error.WriteLine("[$($r.agent):$($r.state)] $($r.detail)") }
        $results += $r
    }
    $allOk = (@($results | Where-Object { -not $_.ok }).Count -eq 0)
    [ordered]@{
        status      = $(if ($allOk) { 'ok' } else { 'error' })
        ok          = $allOk
        source_repo = $SourceRepo
        mirrors     = $results
    } | ConvertTo-Json -Depth 5 | Write-Output
    exit $(if ($allOk) { 0 } else { 1 })
}

function Emit-Result([bool]$Ok, [string]$Status, [string]$Detail, [string]$Backup = '') {
    if (-not $Json) {
        [Console]::Error.WriteLine("[$Status] $Detail")
    }
    [ordered]@{
        status         = $(if ($Ok) { 'ok' } else { 'error' })
        ok             = $Ok
        junction_state = $Status
        source_repo    = $SourceRepo
        mirror_path    = $MirrorLink
        backup_path    = $Backup
        detail         = $Detail
    } | ConvertTo-Json -Depth 4 | Write-Output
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
