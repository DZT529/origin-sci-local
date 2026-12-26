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
$SkillsRoot      = Split-Path -Parent $LocalRoot
$UpstreamPs1     = Join-Path $SkillsRoot "origin-sci-pipeline\scripts\invoke_sciorigin.ps1"
if (-not (Test-Path -LiteralPath $UpstreamPs1)) {
    $UpstreamPs1 = Join-Path $env:USERPROFILE ".claude\skills\origin-sci-pipeline\scripts\invoke_sciorigin.ps1"
}
$GuardPy    = Join-Path $LocalScriptsDir "local_guard.py"
$ParallelPy = Join-Path $LocalScriptsDir "parallel_runner.py"
$BootstrapPy = Join-Path $LocalScriptsDir "worker_bootstrap.py"
$EmbedPptPy = Join-Path $LocalRoot "postprocess\embed_ppt.py"
$ComposePy  = Join-Path $LocalRoot "postprocess\compose_journal_figure.py"
$AdapterPy  = Join-Path $LocalScriptsDir "data_adapter.py"
$SelfTestPy = Join-Path $LocalScriptsDir "self_test.py"

if ($RawArgs.Count -eq 0) {
    Write-Output "Usage: invoke_local.ps1 <doctor|sync-junction|init-workspace|switch-origin|recommend-style|audit-palette|ingest-data|self-test|init-preset|inspect|validate|run|run-batch|run-parallel|plot-and-compose|compose|plot-and-embed|embed-ppt|build-hybrid|audit-pdf> [args...]"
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

if ($SubCmd -eq "audit-palette") {
    & $Py -B $GuardPy audit-palette @PassArray
    exit $LASTEXITCODE
}

if ($SubCmd -eq "init-preset") {
    & $Py -B $GuardPy init-preset @PassArray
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

if ($SubCmd -in @("run", "run-batch", "run-parallel", "plot-and-embed", "plot-and-compose", "embed-ppt")) {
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
    Write-Output "=== CURRENT INSTALLED ORIGINS & COM BINDING ==="
    & $Py -B $GuardPy health
    Write-Output ""
    Write-Output "To switch Windows COM server between Origin 2025 and Origin 2026, run ONE of these in an Administrator PowerShell:"
    Write-Output '  # Switch COM to Origin 2026 (v10.3.5):'
    Write-Output '  Start-Process -Verb RunAs -FilePath "D:\origin\Origin64.exe" -ArgumentList "/regserver"'
    Write-Output '  # Switch COM to Origin 2025b (v10.2.5):'
    Write-Output '  Start-Process -Verb RunAs -FilePath "D:\origin2025\Origin64.exe" -ArgumentList "/regserver"'
    exit 0
}

if ($SubCmd -eq "doctor" -and $PassThrough -notcontains "--live") {
    & pwsh -NoProfile -File $UpstreamPs1 doctor @PassArray
    $ec = $LASTEXITCODE
    Write-Output "=== LOCAL HEALTH & JUNCTION CHECK ==="
    & $Py -B $GuardPy health
    exit $ec
}

function Get-TargetConfigs([System.Collections.Generic.List[string]]$Tokens, [string]$CmdName) {
    $cfgs = New-Object System.Collections.Generic.List[string]
    $outputValueFlags = @("--out", "-o", "--output", "--manifest-out", "--color-lock")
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

$ConfigList = @(Get-TargetConfigs $PassThrough $SubCmd)

# Batch commands reuse one isolated worker unless --skip-origin is passed.
$SkipOrigin = ($PassThrough -contains "--skip-origin")
$UseIsolatedRun = ($SubCmd -in @("run", "run-batch", "plot-and-embed", "plot-and-compose")) -and (-not $SkipOrigin) -and ($ConfigList.Count -gt 0)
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
        Write-Output $runOutput
        if ($ExitCode -ne 0) { exit $ExitCode }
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
                exit 2
            }
            $chosen
        })
        Write-Output "=== COMPOSING JOURNAL FIGURE ($ComposeLayout, ${ComposeWidthMm}mm) ==="
        $ComposePdf = [System.IO.Path]::ChangeExtension($ComposeOut, ".pdf")
        & $Py -B $ComposePy --panels @imgArr --layout $ComposeLayout --width-mm $ComposeWidthMm --tag-style $ComposeTag --out-png $ComposeOut --out-pdf $ComposePdf
        exit $LASTEXITCODE
    }
    if ($SubCmd -ne "plot-and-embed" -or -not $PptxTarget) {
        & $Py -B $ParallelPy @pArgs
        exit $LASTEXITCODE
    }
    $runOutput = & $Py -B $ParallelPy @pArgs
    $ExitCode = $LASTEXITCODE
    Write-Output $runOutput
    if ($ExitCode -ne 0) { exit $ExitCode }

    $run = ($runOutput -join "`n") | ConvertFrom-Json
    Write-Output "=== EMBEDDING INTO PPTX ==="
    if ($run.manifest_path -and (Test-Path -LiteralPath $run.manifest_path -PathType Leaf)) {
        & $Py -B $EmbedPptPy --manifest $run.manifest_path --pptx $PptxTarget --slide-mode $SlideMode --deck-title $DeckTitle --batch-size $BatchSize
        exit $LASTEXITCODE
    }
    $opjuArr = @(foreach ($item in $run.items) {
        if (-not $item.result.opju -or -not (Test-Path -LiteralPath $item.result.opju -PathType Leaf)) {
            [Console]::Error.WriteLine("No OPJU produced for $($item.config)")
            exit 2
        }
        $item.result.opju
    })
    & $Py -B $EmbedPptPy --opju @opjuArr --pptx $PptxTarget --slide-mode $SlideMode --deck-title $DeckTitle --batch-size $BatchSize
    exit $LASTEXITCODE
}

$EffectiveSub = if ($SubCmd -eq "plot-and-embed") { "run-batch" } else { $SubCmd }

# Pre-flight local guard for single-session validate / run / run-batch / plot-and-embed
if ((-not $SkipLocalGuard) -and ($SubCmd -in @("validate", "run", "run-batch", "plot-and-embed"))) {
    foreach ($cfg in $ConfigList) {
        $gArgs = @("validate", $cfg, "--target", $TargetMode)
        if ($AutoFix) { $gArgs += "--fix" }
        $guardOut = & $Py -B $GuardPy @gArgs
        if ($LASTEXITCODE -ne 0) {
            Write-Output $guardOut
            exit $LASTEXITCODE
        }
        if ($AutoFix) {
            Write-Output $guardOut
        }
    }
}

$RunStartedEpoch = [DateTimeOffset]::UtcNow.ToUnixTimeSeconds()
if ($SubCmd -eq "validate" -and $ConfigList.Count -gt 1) {
    $ExitCode = 0
    $NonCfgFlags = @($PassArray | Where-Object { $ConfigList -notcontains $_ })
    foreach ($cfg in $ConfigList) {
        & $Py -B $BootstrapPy validate $cfg @NonCfgFlags
        if ($LASTEXITCODE -ne 0) { $ExitCode = $LASTEXITCODE; break }
    }
} else {
    & $Py -B $BootstrapPy $EffectiveSub @PassArray
    $ExitCode = $LASTEXITCODE
}

if ($ExitCode -eq 0 -and (-not $NoPostAudit) -and ($SubCmd -in @("run", "run-batch", "plot-and-embed")) -and $ConfigList.Count -gt 0) {
    Write-Output "=== LOCAL POST-EXPORT AUDIT ==="
    & $Py -B $GuardPy post-audit @ConfigList --run-started-epoch $RunStartedEpoch
    if ($LASTEXITCODE -ne 0) { $ExitCode = $LASTEXITCODE }
}

exit $ExitCode
