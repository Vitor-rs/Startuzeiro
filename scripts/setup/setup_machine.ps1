<#
.SYNOPSIS
    Configura uma nova máquina Windows para o projeto Startuzeiro v2 (sem chaves hardcoded).
.DESCRIPTION
    Verifica pré-requisitos (uv, git, agy, gcloud, obsidian), cria .env a partir do placeholder
    se necessário, instala/atualiza Scrapling[all] + navegadores, registra o servidor MCP
    'scrapling' no Antigravity, opcionalmente puxa segredos do Google Cloud Secret Manager
    (projeto startuzeiro-lab) e constrói o Lakehouse DuckDB.
#>
param(
    [switch]$SkipScrapling,
    [switch]$SkipSecrets,
    [switch]$SkipLakehouse
)

$ErrorActionPreference = "Stop"
$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
Set-Location $RepoRoot

Write-Host "`n=== Startuzeiro v2 — Setup de Máquina ===" -ForegroundColor Cyan
Write-Host "Repositório: $RepoRoot"

# 1. Verificar ferramentas base
$Tools = @("uv", "git", "agy", "gcloud", "obsidian", "node", "ffmpeg", "ffprobe")
foreach ($t in $Tools) {
    $cmd = Get-Command $t -ErrorAction SilentlyContinue
    if ($cmd) {
        Write-Host "  [OK] $t -> $($cmd.Source)" -ForegroundColor Green
    } else {
        Write-Host "  [AVISO] $t não encontrado no PATH." -ForegroundColor Yellow
    }
}

# 2. Garantir .env a partir de placeholder ANTES do pull de segredos
if (-not (Test-Path (Join-Path $RepoRoot ".env"))) {
    Copy-Item (Join-Path $RepoRoot ".env.example") (Join-Path $RepoRoot ".env")
    Write-Host "  [INFO] .env criado a partir de .env.example (placeholders)." -ForegroundColor Yellow
}

# 3. Instalar/atualizar Scrapling + navegadores + MCP no Antigravity
if (-not $SkipScrapling) {
    Write-Host "`n--- Instalando Scrapling[all] via uv tool ---" -ForegroundColor Cyan
    $prevPref = $ErrorActionPreference
    $ErrorActionPreference = "Continue"
    uv tool install --python 3.13 --force "scrapling[all]"
    if ($LASTEXITCODE -ne 0) {
        Write-Host "Fallback para Python 3.12..." -ForegroundColor Yellow
        uv tool install --python 3.12 --force "scrapling[all]"
    }
    $scraplingExit = $LASTEXITCODE
    $ErrorActionPreference = $prevPref
    if ($scraplingExit -ne 0) {
        Write-Host "  [AVISO] Falha ao instalar scrapling[all] (exit=$scraplingExit)." -ForegroundColor Yellow
    }

    $scraplingExe = Join-Path $env:USERPROFILE ".local\bin\scrapling.exe"
    $scraplingMcpExe = Join-Path $env:USERPROFILE ".local\bin\scrapling-mcp.exe"
    if (Test-Path $scraplingExe) {
        $prevPref = $ErrorActionPreference
        $ErrorActionPreference = "Continue"
        & $scraplingExe install
        $ErrorActionPreference = $prevPref
    }
    if ((Test-Path $scraplingMcpExe) -and (Get-Command agy -ErrorAction SilentlyContinue)) {
        agy mcp add scrapling $scraplingMcpExe
        Write-Host "  [OK] MCP 'scrapling' registrado no Antigravity." -ForegroundColor Green
    }
    $nodeCmd = Get-Command node -ErrorAction SilentlyContinue
    $apifyLauncher = Join-Path $RepoRoot "scripts\utilitarios\apify_mcp_launcher.mjs"
    if ($nodeCmd -and (Test-Path $apifyLauncher) -and (Get-Command agy -ErrorAction SilentlyContinue)) {
        agy mcp add apify $nodeCmd.Source $apifyLauncher
        Write-Host "  [OK] MCP stdio 'apify' registrado no Antigravity (via .env / Secret Manager)." -ForegroundColor Green
    }
}

# 4. Sincronizar segredos do Google Cloud Secret Manager (sem alterar projeto global)
if (-not $SkipSecrets) {
    Write-Host "`n--- Verificando Google Cloud Secret Manager (startuzeiro-lab) ---" -ForegroundColor Cyan
    if (Get-Command gcloud -ErrorAction SilentlyContinue) {
        $prevPref = $ErrorActionPreference
        $ErrorActionPreference = "Continue"
        uv run scripts/setup/sync_secrets.py pull
        $pullExit = $LASTEXITCODE
        $ErrorActionPreference = $prevPref
        if ($pullExit -ne 0) {
            Write-Host "  [AVISO] Não foi possível puxar segredos (rode 'gcloud auth login' se necessário)." -ForegroundColor Yellow
        }
    }
}

# 5. Construir índice DuckDB Lakehouse
if (-not $SkipLakehouse) {
    Write-Host "`n--- Construindo DuckDB Lakehouse ---" -ForegroundColor Cyan
    uv run scripts/utilitarios/lakehouse_index.py build
}

Write-Host "`n[CONCLUÍDO] Máquina pronta para o Startuzeiro v2! Reinicie a sessão do Antigravity para carregar MCPs/skills/hooks.`n" -ForegroundColor Green
