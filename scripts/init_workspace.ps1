param(
    [Parameter(Mandatory = $true, Position = 0)]
    [string]$WorkspacePath
)
Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8

$RepoRoot   = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$SchemaPath = ($RepoRoot -replace '\\', '/') + '/schemas/paper_colors.schema.json'
$RulesPath  = Join-Path $RepoRoot 'styles\scenario_rules.json'

$Root = [System.IO.Path]::GetFullPath($WorkspacePath)
foreach ($sub in @('00_raw', '01_configs', '02_build', '03_release')) {
    $p = Join-Path $Root $sub
    if (-not (Test-Path -LiteralPath $p)) {
        New-Item -ItemType Directory -Path $p -Force | Out-Null
    }
}

$ColorFile = Join-Path $Root 'paper_colors.json'
if (-not (Test-Path -LiteralPath $ColorFile)) {
    $rulesObj = Get-Content -LiteralPath $RulesPath -Raw -Encoding UTF8 | ConvertFrom-Json
    $payload  = [ordered]@{
        '$schema' = $SchemaPath
        '_comment' = 'Paper-wide entity color lock table (pass --color-lock .\paper_colors.json to init-preset)'
        'entities' = $rulesObj.entity_color_lock_defaults
    } | ConvertTo-Json -Depth 6
    [System.IO.File]::WriteAllText($ColorFile, $payload + "`n", [System.Text.UTF8Encoding]::new($false))
}

$WsGitignore = Join-Path $Root '.gitignore'
if (-not (Test-Path -LiteralPath $WsGitignore)) {
    $ig = @(
        '02_build/*.tmp.*',
        '02_build/origin_run_manifest_*.json',
        '*.bak'
    ) -join "`n"
    [System.IO.File]::WriteAllText($WsGitignore, $ig + "`n", [System.Text.UTF8Encoding]::new($false))
}

$OutObj = [ordered]@{
    status         = 'ok'
    workspace      = $Root
    directories    = @('00_raw', '01_configs', '02_build', '03_release')
    paper_colors   = $ColorFile
}
$OutObj | ConvertTo-Json -Depth 4 | Write-Output
