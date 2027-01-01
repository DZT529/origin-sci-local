# Decoupled Local Wrapper for OriginSci (origin-sci-local)
# Features:
# - Auto-locks SCIORIGIN_PYTHON to D:\conda-envs\hfo2-plot\python.exe
# - Pre-validates configs & --manifest batches (journal/PPT separation, font floors, exact-case whitelist, optional --fix)
# - Uses one shared Origin automation slot, with per-task timeouts and owned PID reaping
# - Automatically runs post-export .opju + PDF audit after run/run-batch/run-parallel
# - Supports one-shot `plot-and-embed` (validate -> run/run-parallel -> post-audit -> embed-ppt)
Set-StrictMode -Version Latest
$RawArgs = @($args | ForEach-Object { [string]$_ })
$ErrorActionPreference = "Stop"
[Console]::InputEncoding  = [System.Text.Encoding]::UTF8
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$env:PYTHONUTF8 = "1"
$env:PYTHONIOENCODING = "utf-8"
$env:PYTHONDONTWRITEBYTECODE = "1"
$env:PYTHONNOUSERSITE = "1"

$LocalScriptsDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$LocalRoot       = Split-Path -Parent $LocalScriptsDir
$LocalCfgFile    = Join-Path $LocalRoot "env\local_config.json"
$ConfiguredPy    = ""
if (Test-Path -LiteralPath $LocalCfgFile) {
    try {
        $cfgObj = Get-Content -LiteralPath $LocalCfgFile -Raw -Encoding UTF8 | ConvertFrom-Json
        if ($cfgObj.python_exe) { $ConfiguredPy = [string]$cfgObj.python_exe }
    } catch {}
}

$DefaultPy = if ($ConfiguredPy -and (Test-Path -LiteralPath $ConfiguredPy)) { $ConfiguredPy } else { "D:\conda-envs\hfo2-plot\python.exe" }
if (Test-Path -LiteralPath $DefaultPy) {
    if (-not $env:SCIORIGIN_PYTHON -or -not (Test-Path -LiteralPath $env:SCIORIGIN_PYTHON)) {
        $env:SCIORIGIN_PYTHON = $DefaultPy
    }
}
$Py = if ($env:SCIORIGIN_PYTHON -and (Test-Path -LiteralPath $env:SCIORIGIN_PYTHON)) { $env:SCIORIGIN_PYTHON } else { "python" }
if (Test-Path -LiteralPath $Py) {
    $PyHome = Split-Path -Parent (Resolve-Path -LiteralPath $Py).Path
    $CondaBins = @(
        $PyHome,
        (Join-Path $PyHome "Library\bin"),
        (Join-Path $PyHome "Library\mingw-w64\bin"),
        (Join-Path $PyHome "Library\usr\bin"),
        (Join-Path $PyHome "Scripts"),
        (Join-Path $PyHome "DLLs")
    ) | Where-Object { Test-Path -LiteralPath $_ }
    if ($CondaBins.Count -gt 0) {
        $env:PATH = ($CondaBins -join ";") + ";" + $env:PATH
    }
}
$SkillsRoot      = Split-Path -Parent $LocalRoot
$UpstreamPs1     = Join-Path $SkillsRoot "origin-sci-pipeline\scripts\invoke_sciorigin.ps1"
if (-not (Test-Path -LiteralPath $UpstreamPs1)) {
    foreach ($candRel in @(
        ".config\magpie\library\skills\origin-sci-pipeline\scripts\invoke_sciorigin.ps1",
        ".claude\skills\origin-sci-pipeline\scripts\invoke_sciorigin.ps1",
        ".codex\skills\origin-sci-pipeline\scripts\invoke_sciorigin.ps1",
        ".agents\skills\origin-sci-pipeline\scripts\invoke_sciorigin.ps1"
    )) {
        $candAbs = Join-Path $env:USERPROFILE $candRel
        if (Test-Path -LiteralPath $candAbs) { $UpstreamPs1 = $candAbs; break }
    }
}
$GuardPy    = Join-Path $LocalScriptsDir "local_guard.py"
$ParallelPy = Join-Path $LocalScriptsDir "parallel_runner.py"
$BootstrapPy = Join-Path $LocalScriptsDir "worker_bootstrap.py"
$EmbedPptPy = Join-Path $LocalRoot "postprocess\embed_ppt.py"
$ComposePy  = Join-Path $LocalRoot "postprocess\compose_journal_figure.py"
$AdapterPy  = Join-Path $LocalScriptsDir "data_adapter.py"
$SelfTestPy = Join-Path $LocalScriptsDir "self_test.py"

if ($RawArgs.Count -eq 0 -or $RawArgs[0] -in @("help", "--help", "-h", "/?")) {
    $helpObj = [ordered]@{
        status      = "ok"
        skill       = "origin-sci-local"
        version     = "1.11.0"
        python_exe  = $Py
        commands    = [ordered]@{
            workspace_and_health = @("init-workspace <dir>", "doctor [--live] [--uff-audit]", "uff-clean [--dry-run|--apply] [--prune-stray-exports]", "uff-rollback --backup-id <ID> [--apply]", "sync-junction [-CheckOnly] [-AllAgents]", "switch-origin", "self-test [--quick|--live]")
            data_and_style       = @("inspect-intent [<file>] [--intent ...] [--journal ...]", "ingest-data <file> [--metrics] [--convert-unit eV_to_meV|meV_to_eV|A_to_nm|nm_to_A]", "recommend-style [--data-type ...] [--journal ...]", "audit-palette --palette <name>", "inspect <file>")
            scaffold_and_guard   = @("init-preset <auto|tpl_id|--list> --target journal|ppt --theme <theme> [--data <file>] [--intent ...] [--aspect standard|wide_2x1|dos_narrow|square_1x1] [--color-lock] --out <cfg.json>", "validate <cfg.json...> [--target journal|ppt] [--fix]")
            plot_and_deliver     = @("auto-plot <data_file> [--out-dir <dir>] [--target journal|ppt] [--intent ...] [--journal ...] [--color-lock] [--dry-run]", "run <cfg.json>", "run-parallel <cfg.json...> [--resume] [--recycle-every 4]", "plot-and-compose <cfg.json...> --layout 1x2 --width-mm 180 --out <composite.png>", "compose --panels <img...> --layout ... --out-png ...", "export-compose <file.opju> -o <out.tif> [--dpi 600]", "sync-layout --from <ref.opju> --to <target.opju> [--panel-map ...] [--export-tif <out.tif>]", "plot-and-embed <cfg.json...> --target ppt --pptx <slides.pptx> --slide-mode grid_1x2", "embed-ppt --opju <file...> --pptx <out.pptx>", "build-hybrid --inputs <POSCAR/.opju...> --pptx <out.pptx>", "audit-pdf <file.pdf>")
        }
        exit_codes  = [ordered]@{
            "0"   = "Success"
            "2"   = "Execution / audit failure"
            "10"  = "Deterministic config / schema / missing-file validation error (do NOT blind-retry; fix input)"
            "12"  = "Python / environment missing"
            "124" = "Hard timeout"
        }
    }
    Write-Output ($helpObj | ConvertTo-Json -Depth 5)
    exit 0
}

$SubCmd = $RawArgs[0]
$Rest   = if ($RawArgs.Count -gt 1) { @($RawArgs[1..($RawArgs.Count - 1)]) } else { @() }

# Extract local-only flags
$TargetMode     = "auto"
$RunMode        = "regression"
$ResumeRun      = $false
$SkipLocalGuard = $false
$AutoFix        = $false
$NoPostAudit    = $false
$Workers        = 1
$TaskTimeoutS   = 120
$AutoHeal       = 0
$PptxTarget     = ""
$SlideMode      = "one_per_slide"
$DeckTitle      = "OriginSci Figure Overview"
$BatchSize      = 2
$RecycleEvery   = 4
$MaxRetries     = 1
$QuietMode      = $false
$ComposeOut     = ""
$ComposeLayout  = "1x2"
$ComposeWidthMm = 180
$ComposeTag     = "nature"
$PassThrough    = New-Object System.Collections.Generic.List[string]

$Rest = @($Rest)
for ($i = 0; $i -lt $Rest.Count; $i++) {
    $tok = $Rest[$i]
    if ($tok -eq "--target" -and ($i + 1) -lt $Rest.Count) {
        if ($SubCmd -eq "init-preset") { $PassThrough.Add($tok); $PassThrough.Add($Rest[$i + 1]); $i++; continue }
        $TargetMode = $Rest[$i + 1]; $i++; continue
    }
    if ($tok -eq "--mode" -and ($i + 1) -lt $Rest.Count) { $RunMode = $Rest[$i + 1]; $i++; continue }
    if ($tok -eq "--resume") { $ResumeRun = $true; continue }
    if ($tok -eq "--skip-local-guard") { $SkipLocalGuard = $true; continue }
    if ($tok -eq "--fix") { $AutoFix = $true; continue }
    if ($tok -eq "--no-post-audit") { $NoPostAudit = $true; continue }
    if ($tok -eq "--workers" -and ($i + 1) -lt $Rest.Count) { $Workers = [int]$Rest[$i + 1]; $i++; continue }
    if ($tok -eq "--timeout-s" -and ($i + 1) -lt $Rest.Count) { $TaskTimeoutS = [int]$Rest[$i + 1]; $i++; continue }
    if ($tok -eq "--auto-heal" -and ($i + 1) -lt $Rest.Count) { $AutoHeal = [int]$Rest[$i + 1]; $PassThrough.Add($tok); $PassThrough.Add($Rest[$i + 1]); $i++; continue }
    if ($SubCmd -eq "plot-and-embed" -and $tok -eq "--pptx" -and ($i + 1) -lt $Rest.Count) { $PptxTarget = $Rest[$i + 1]; $i++; continue }
    if ($SubCmd -eq "plot-and-embed" -and $tok -eq "--slide-mode" -and ($i + 1) -lt $Rest.Count) { $SlideMode = $Rest[$i + 1]; $i++; continue }
    if ($SubCmd -eq "plot-and-embed" -and $tok -eq "--deck-title" -and ($i + 1) -lt $Rest.Count) { $DeckTitle = $Rest[$i + 1]; $i++; continue }
    if ($SubCmd -eq "plot-and-embed" -and $tok -eq "--batch-size" -and ($i + 1) -lt $Rest.Count) { $BatchSize = [int]$Rest[$i + 1]; $i++; continue }
    if ($tok -eq "--recycle-every" -and ($i + 1) -lt $Rest.Count) { $RecycleEvery = [int]$Rest[$i + 1]; $i++; continue }
    if ($tok -eq "--max-retries" -and ($i + 1) -lt $Rest.Count) { $MaxRetries = [int]$Rest[$i + 1]; $i++; continue }
    if ($tok -eq "--quiet") { $QuietMode = $true; continue }
    if ($SubCmd -eq "plot-and-compose" -and $tok -eq "--out" -and ($i + 1) -lt $Rest.Count) { $ComposeOut = $Rest[$i + 1]; $i++; continue }
    if ($SubCmd -eq "plot-and-compose" -and $tok -eq "--layout" -and ($i + 1) -lt $Rest.Count) { $ComposeLayout = $Rest[$i + 1]; $i++; continue }
    if ($SubCmd -eq "plot-and-compose" -and $tok -eq "--width-mm" -and ($i + 1) -lt $Rest.Count) { $ComposeWidthMm = [double]$Rest[$i + 1]; $i++; continue }
    if ($SubCmd -eq "plot-and-compose" -and $tok -eq "--tag-style" -and ($i + 1) -lt $Rest.Count) { $ComposeTag = $Rest[$i + 1]; $i++; continue }
    $PassThrough.Add($tok)
}

$PassArray = @($PassThrough.ToArray())

if ($SubCmd -eq "sync-junction") {
    & pwsh -NoProfile -File (Join-Path $LocalScriptsDir "sync_junction.ps1") @PassArray
    exit $LASTEXITCODE
}

if ($SubCmd -eq "init-workspace") {
    & pwsh -NoProfile -File (Join-Path $LocalScriptsDir "init_workspace.ps1") @PassArray
    exit $LASTEXITCODE
}

if ($SubCmd -eq "recommend-style") {
    & $Py -B $GuardPy recommend-style @PassArray
    exit $LASTEXITCODE
}

if ($SubCmd -eq "inspect-intent") {
    & $Py -B $GuardPy inspect-intent @PassArray
    exit $LASTEXITCODE
}

if ($SubCmd -eq "audit-palette") {
    & $Py -B $GuardPy audit-palette @PassArray
    exit $LASTEXITCODE
}

if ($SubCmd -eq "init-preset") {
    & $Py -B $GuardPy init-preset @PassArray
    exit $LASTEXITCODE
}

if ($SubCmd -eq "auto-plot") {
    & $Py -B $GuardPy auto-plot @PassArray
    exit $LASTEXITCODE
}

if ($SubCmd -eq "audit-pdf") {
    & $Py -B $GuardPy audit-pdf @PassArray
    exit $LASTEXITCODE
}

if ($SubCmd -eq "ingest-data") {
    & $Py -B $AdapterPy @PassArray
    exit $LASTEXITCODE
}

if ($SubCmd -eq "self-test") {
    & $Py -B $SelfTestPy @PassArray
    exit $LASTEXITCODE
}

if ($SubCmd -eq "compose") {
    & $Py -B $ComposePy @PassArray
    exit $LASTEXITCODE
}

if ($SubCmd -eq "build-hybrid") {
    $HybridPy = Join-Path $LocalRoot "postprocess\build_journal_figure.py"
    & $Py -B $HybridPy @PassArray
    exit $LASTEXITCODE
}

if ($SubCmd -in @("uff-clean", "uff-rollback")) {
    if (-not (Test-Path -LiteralPath $UpstreamPs1)) {
        Write-Output '{"status":"error","error_code":"UPSTREAM_NOT_FOUND","error":"uff-clean / uff-rollback requires sibling origin-sci-pipeline (>= v9.7.4)."}'
        exit 12
    }
    & pwsh -NoProfile -File $UpstreamPs1 $SubCmd @PassArray
    exit $LASTEXITCODE
}

function Get-TargetConfigs([System.Collections.Generic.List[string]]$Tokens, [string]$CmdName) {
    $cfgs = New-Object System.Collections.Generic.List[string]
    $configSubCmds = @("validate", "run", "run-batch", "run-parallel", "plot-and-compose", "plot-and-embed")
    if ($CmdName -notin $configSubCmds) { return $cfgs }
    $outputValueFlags = @("--out", "-o", "--output", "--manifest-out", "--color-lock", "--layout-spec", "--patch", "--style-out", "--report-out", "--paper-style", "--template")
    for ($j = 0; $j -lt $Tokens.Count; $j++) {
        $prevTok = if ($j -gt 0) { $Tokens[$j - 1] } else { "" }
        if ($Tokens[$j] -eq "--manifest" -and ($j + 1) -lt $Tokens.Count) {
            $mf = $Tokens[$j + 1]
            if (-not (Test-Path -LiteralPath $mf)) {
                [Console]::Out.WriteLine(([ordered]@{ status = "error"; error_code = "MANIFEST_NOT_FOUND"; path = $mf } | ConvertTo-Json -Compress))
                exit 10
            }
            $expanded = & $Py -B $GuardPy expand-manifest $mf
            foreach ($ep in $expanded) {
                if ($ep -and (Test-Path -LiteralPath $ep)) { $cfgs.Add($ep) }
            }
            $j++
            continue
        }
        if ($outputValueFlags -contains $prevTok) { continue }
        if ($Tokens[$j] -match '\.json$') {
            if (Test-Path -LiteralPath $Tokens[$j]) {
                $cfgs.Add($Tokens[$j])
            } elseif ($CmdName -in @("validate", "run", "run-batch", "run-parallel", "plot-and-compose", "plot-and-embed")) {
                [Console]::Out.WriteLine(([ordered]@{ status = "error"; error_code = "CONFIG_NOT_FOUND"; path = $Tokens[$j] } | ConvertTo-Json -Compress))
                exit 10
            }
        }
    }
    return $cfgs
}

$PreCheckedConfigList = $null
if ($SubCmd -in @("run", "run-batch", "run-parallel", "plot-and-embed", "plot-and-compose")) {
    # Fail fast with exit code 10 on missing config/manifest paths before checking heavy runtime deps.
    $PreCheckedConfigList = @(Get-TargetConfigs $PassThrough $SubCmd)
}

if ($SubCmd -in @("run", "run-batch", "run-parallel", "plot-and-embed", "plot-and-compose", "embed-ppt", "export-compose", "sync-layout")) {
    $preflightOut = & $Py -B $GuardPy preflight
    if ($LASTEXITCODE -ne 0) {
        if ($Py -ne $DefaultPy -and (Test-Path -LiteralPath $DefaultPy)) {
            $Py = $DefaultPy
            $env:SCIORIGIN_PYTHON = $DefaultPy
            $preflightOut = & $Py -B $GuardPy preflight
        }
        if ($LASTEXITCODE -ne 0) {
            Write-Output $preflightOut
            exit $LASTEXITCODE
        }
    }
}

if ($SubCmd -eq "embed-ppt") {
    & $Py -B $EmbedPptPy @PassArray
    exit $LASTEXITCODE
}

if ($SubCmd -eq "switch-origin") {
    $locRaw = & $Py -B $GuardPy health
    $healthObj = $null
    try { $healthObj = ($locRaw -join "`n") | ConvertFrom-Json } catch { $healthObj = ($locRaw -join "`n") }
    $swObj = [ordered]@{
        status          = "ok"
        workflow        = "switch-origin"
        health          = $healthObj
        note            = "Run ONE of switch_commands in an elevated (Administrator) PowerShell to rebind Windows Origin COM server."
        switch_commands = [ordered]@{
            origin_2026  = 'Start-Process -Verb RunAs -FilePath "D:\origin\Origin64.exe" -ArgumentList "/regserver"'
            origin_2025b = 'Start-Process -Verb RunAs -FilePath "D:\origin2025\Origin64.exe" -ArgumentList "/regserver"'
        }
    }
    Write-Output ($swObj | ConvertTo-Json -Depth 10)
    exit 0
}

if ($SubCmd -eq "doctor") {
    $locRaw = & $Py -B $GuardPy health
    $locEc  = $LASTEXITCODE
    $locObj = $null
    try { $locObj = ($locRaw -join "`n") | ConvertFrom-Json -AsHashtable } catch { $locObj = ($locRaw -join "`n") }

    if ($PassThrough -contains "--live") {
        $upRaw = & $Py -B $BootstrapPy doctor @PassArray
        $ec    = $LASTEXITCODE
    } elseif (Test-Path -LiteralPath $UpstreamPs1) {
        $upRaw = & pwsh -NoProfile -File $UpstreamPs1 doctor @PassArray
        $ec    = $LASTEXITCODE
    } else {
        $standaloneObj = [ordered]@{
            status               = $(if ($locEc -eq 0) { "ok" } else { "error" })
            mode                 = "standalone"
            upstream_pipeline_ok = $false
            upstream_note        = "Sibling origin-sci-pipeline not installed in this environment; reporting local extension health."
            local_extension      = $locObj
        }
        Write-Output ($standaloneObj | ConvertTo-Json -Depth 10)
        exit $locEc
    }

    try {
        $upObj = ($upRaw -join "`n") | ConvertFrom-Json -AsHashtable
        if (-not $upObj.ContainsKey("status")) {
            $upObj["status"] = $(if ($ec -eq 0) { "ok" } else { "error" })
        }
        $upObj["local_extension"] = $locObj
        Write-Output ($upObj | ConvertTo-Json -Depth 10)
    } catch {
        Write-Output ([ordered]@{ status = $(if ($ec -eq 0) { "ok" } else { "error" }); upstream_raw = ($upRaw -join "`n"); local_extension = $locObj } | ConvertTo-Json -Depth 10)
    }
    exit $ec
}

[string[]]$ConfigList = @(if ($null -ne $PreCheckedConfigList) { $PreCheckedConfigList } else { Get-TargetConfigs $PassThrough $SubCmd })

# Batch commands reuse one isolated worker unless --skip-origin is passed.
$SkipOrigin = ($PassThrough -contains "--skip-origin")
$UseIsolatedRun = ($SubCmd -in @("run", "run-batch", "plot-and-embed", "plot-and-compose")) -and (-not $SkipOrigin) -and (@($ConfigList).Count -gt 0)
$UseParallel = ($SubCmd -eq "run-parallel") -or $UseIsolatedRun
if ($SubCmd -eq "plot-and-embed" -and $PptxTarget -and -not $UseIsolatedRun) {
    Write-Output '{"status":"error","error_code":"NATIVE_PLOT_REQUIRED","error":"plot-and-embed requires valid configs and native OPJU output from this run."}'
    exit 2
}
if ($UseParallel) {
    $effW = if ($SubCmd -eq "run") { 1 } else { $Workers }
    $pArgs = @($ConfigList) + @("--workers", "$effW", "--timeout-s", "$TaskTimeoutS", "--auto-heal", "$AutoHeal", "--target", "$TargetMode", "--mode", "$RunMode", "--recycle-every", "$RecycleEvery", "--max-retries", "$MaxRetries")
    if ($ResumeRun) { $pArgs += "--resume" }
    if ($AutoFix) { $pArgs += "--fix" }
    if ($SkipLocalGuard) { $pArgs += "--skip-local-guard" }
    if ($NoPostAudit) { $pArgs += "--no-post-audit" }
    if ($QuietMode) { $pArgs += "--quiet" }
    if ($SubCmd -eq "plot-and-compose") {
        if (-not $ComposeOut) {
            Write-Output '{"status":"error","error_code":"MISSING_COMPOSE_OUT","error":"plot-and-compose requires --out <path.png>."}'
            exit 2
        }
        $runOutput = & $Py -B $ParallelPy @pArgs
        $ExitCode = $LASTEXITCODE
        if ($ExitCode -ne 0) {
            Write-Output ($runOutput -join "`n")
            exit $ExitCode
        }
        $run = ($runOutput -join "`n") | ConvertFrom-Json
        $imgArr = @(foreach ($item in $run.items) {
            $chosen = ""
            if ($item.PSObject.Properties["primary_raster"] -and $item.primary_raster -and (Test-Path -LiteralPath $item.primary_raster -PathType Leaf)) {
                $chosen = [string]$item.primary_raster
            }
            if (-not $chosen -and $item.result -and $item.result.PSObject.Properties["exports"] -and $item.result.exports) {
                foreach ($ex in $item.result.exports) {
                    if ([string]$ex -match '\.(png|tif|tiff)$' -and (Test-Path -LiteralPath $ex -PathType Leaf)) {
                        $chosen = [string]$ex
                        break
                    }
                }
            }
            if (-not $chosen -and $item.result -and $item.result.opju) {
                $od = Split-Path -Parent $item.result.opju
                $opjuStem = [System.IO.Path]::GetFileNameWithoutExtension([string]$item.result.opju)
                $cands = @(Get-ChildItem -LiteralPath $od -File -ErrorAction SilentlyContinue | Where-Object { $_.Extension -match '^\.(png|tif|tiff)$' -and $_.Name -notlike "*_panel_*" -and $_.BaseName -notlike "*.tmp" })
                $exact = $cands | Where-Object { $_.BaseName -ieq $opjuStem -or $_.BaseName -like "*$opjuStem*" } | Select-Object -First 1
                $cand  = if ($exact) { $exact } else { $cands | Select-Object -First 1 }
                if ($cand) { $chosen = $cand.FullName }
            }
            if (-not $chosen) {
                [Console]::Error.WriteLine("No exported PNG/TIF found for $($item.config)")
                Write-Output ([ordered]@{ status = "error"; error_code = "MISSING_EXPORTED_RASTER"; config = $item.config; batch_run = $run } | ConvertTo-Json -Depth 10)
                exit 2
            }
            $chosen
        })
        if (-not $QuietMode) {
            [Console]::Error.WriteLine("[plot-and-compose] Composing journal figure ($ComposeLayout, ${ComposeWidthMm}mm)...")
        }
        $ComposePdf = [System.IO.Path]::ChangeExtension($ComposeOut, ".pdf")
        $compOutput = & $Py -B $ComposePy --panels @imgArr --layout $ComposeLayout --width-mm $ComposeWidthMm --tag-style $ComposeTag --out-png $ComposeOut --out-pdf $ComposePdf
        $CompExit = $LASTEXITCODE
        try {
            $compObj = ($compOutput -join "`n") | ConvertFrom-Json
            $merged  = [ordered]@{
                status    = $(if ($CompExit -eq 0) { "ok" } else { "error" })
                workflow  = "plot-and-compose"
                out_png   = $compObj.out_png
                out_pdf   = $compObj.out_pdf
                composite = $compObj
                batch_run = $run
            }
            Write-Output ($merged | ConvertTo-Json -Depth 12)
        } catch {
            Write-Output ($compOutput -join "`n")
        }
        exit $CompExit
    }
    if ($SubCmd -ne "plot-and-embed" -or -not $PptxTarget) {
        & $Py -B $ParallelPy @pArgs
        exit $LASTEXITCODE
    }
    $runOutput = & $Py -B $ParallelPy @pArgs
    $ExitCode = $LASTEXITCODE
    if ($ExitCode -ne 0) {
        Write-Output ($runOutput -join "`n")
        exit $ExitCode
    }

    $run = ($runOutput -join "`n") | ConvertFrom-Json
    if (-not $QuietMode) {
        [Console]::Error.WriteLine("[plot-and-embed] Embedding OPJU graphs into PPTX ($PptxTarget)...")
    }
    if ($run.manifest_path -and (Test-Path -LiteralPath $run.manifest_path -PathType Leaf)) {
        $embOutput = & $Py -B $EmbedPptPy --manifest $run.manifest_path --pptx $PptxTarget --slide-mode $SlideMode --deck-title $DeckTitle --batch-size $BatchSize
        $EmbExit = $LASTEXITCODE
    } else {
        $opjuArr = @(foreach ($item in $run.items) {
            if (-not $item.result.opju -or -not (Test-Path -LiteralPath $item.result.opju -PathType Leaf)) {
                [Console]::Error.WriteLine("No OPJU produced for $($item.config)")
                Write-Output ([ordered]@{ status = "error"; error_code = "MISSING_EXPORTED_OPJU"; config = $item.config; batch_run = $run } | ConvertTo-Json -Depth 10)
                exit 2
            }
            $item.result.opju
        })
        $embOutput = & $Py -B $EmbedPptPy --opju @opjuArr --pptx $PptxTarget --slide-mode $SlideMode --deck-title $DeckTitle --batch-size $BatchSize
        $EmbExit = $LASTEXITCODE
    }
    try {
        $embObj = ($embOutput -join "`n") | ConvertFrom-Json
        $merged = [ordered]@{
            status    = $(if ($EmbExit -eq 0) { "ok" } else { "error" })
            workflow  = "plot-and-embed"
            pptx      = $PptxTarget
            embed_ppt = $embObj
            batch_run = $run
        }
        Write-Output ($merged | ConvertTo-Json -Depth 12)
    } catch {
        Write-Output ($embOutput -join "`n")
    }
    exit $EmbExit
}

$EffectiveSub = if ($SubCmd -eq "plot-and-embed") { "run-batch" } else { $SubCmd }

# Pre-flight local guard for single-session validate / run / run-batch / plot-and-embed
$LocalGuardReports = New-Object System.Collections.Generic.List[object]
if ((-not $SkipLocalGuard) -and ($SubCmd -in @("validate", "run", "run-batch", "plot-and-embed"))) {
    foreach ($cfg in $ConfigList) {
        $gArgs = @("validate", $cfg, "--target", $TargetMode)
        if ($AutoFix) { $gArgs += "--fix" }
        $guardOut = & $Py -B $GuardPy @gArgs
        $gExit = $LASTEXITCODE
        if ($gExit -ne 0) {
            Write-Output ($guardOut -join "`n")
            exit 10
        }
        try { $LocalGuardReports.Add((($guardOut -join "`n") | ConvertFrom-Json)) } catch {}
    }
}

$RunStartedEpoch = [DateTimeOffset]::UtcNow.ToUnixTimeSeconds()
if ($SubCmd -eq "validate" -and $ConfigList.Count -ge 1) {
    $ExitCode = 0
    $HasUpstream = Test-Path -LiteralPath $UpstreamPs1
    $NonCfgFlags = @($PassArray | Where-Object { $ConfigList -notcontains $_ })
    $UpValItems = New-Object System.Collections.Generic.List[object]
    for ($vi = 0; $vi -lt $ConfigList.Count; $vi++) {
        $cfg = $ConfigList[$vi]
        $lgItem = $(if ($vi -lt $LocalGuardReports.Count) { $LocalGuardReports[$vi] } else { $null })
        if ($HasUpstream) {
            $uOut = & $Py -B $BootstrapPy validate $cfg @NonCfgFlags
            $uEc  = $LASTEXITCODE
            if ($uEc -ne 0 -and $ExitCode -eq 0) { $ExitCode = $uEc }
            $uParsed = $null; try { $uParsed = ($uOut -join "`n") | ConvertFrom-Json } catch { $uParsed = ($uOut -join "`n") }
            $UpValItems.Add([ordered]@{ config = $cfg; ok = ($uEc -eq 0); local_guard = $lgItem; upstream_validate = $uParsed })
        } else {
            $uParsed = [ordered]@{ status = "skipped"; mode = "standalone"; note = "Sibling origin-sci-pipeline not installed; validated by local_guard." }
            $lgOk = ($null -eq $lgItem) -or ($lgItem.status -eq "ok")
            if (-not $lgOk -and $ExitCode -eq 0) { $ExitCode = 10 }
            $UpValItems.Add([ordered]@{ config = $cfg; ok = $lgOk; local_guard = $lgItem; upstream_validate = $uParsed })
        }
    }
    if ($ConfigList.Count -eq 1 -and (-not $AutoFix)) {
        $single = $UpValItems[0]
        Write-Output ([ordered]@{ status = $(if ($ExitCode -eq 0) { "ok" } else { "error" }); config = $single.config; local_guard = $single.local_guard; upstream = $single.upstream_validate } | ConvertTo-Json -Depth 10)
    } else {
        Write-Output ([ordered]@{ status = $(if ($ExitCode -eq 0) { "ok" } else { "error" }); validated_count = $UpValItems.Count; items = $UpValItems } | ConvertTo-Json -Depth 10)
    }
    exit $ExitCode
}

$bootOut = & $Py -B $BootstrapPy $EffectiveSub @PassArray
$ExitCode = $LASTEXITCODE

if ($ExitCode -eq 0 -and (-not $NoPostAudit) -and ($SubCmd -in @("run", "run-batch", "plot-and-embed")) -and $ConfigList.Count -gt 0) {
    if (-not $QuietMode) {
        [Console]::Error.WriteLine("[post-audit] Running local post-export audit...")
    }
    $paOut = & $Py -B $GuardPy post-audit @ConfigList --run-started-epoch $RunStartedEpoch
    $paEc  = $LASTEXITCODE
    if ($paEc -ne 0) { $ExitCode = $paEc }
    try {
        $bObj  = ($bootOut -join "`n") | ConvertFrom-Json -AsHashtable
        $paObj = ($paOut -join "`n") | ConvertFrom-Json -AsHashtable
        $bObj["local_post_audit"] = $paObj
        Write-Output ($bObj | ConvertTo-Json -Depth 12)
    } catch {
        Write-Output ($bootOut -join "`n")
    }
} else {
    Write-Output ($bootOut -join "`n")
}

exit $ExitCode
