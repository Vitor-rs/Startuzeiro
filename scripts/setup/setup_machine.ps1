<#
.SYNOPSIS
    Configura uma nova máquina Windows para o projeto Startuzeiro v2 (sem chaves hardcoded).
.DESCRIPTION
    Verifica pré-requisitos (uv, git, agy, gcloud, obsidian), instala/atualiza Scrapling[all]
    + navegadores, registra o servidor MCP 'scrapling' no Antigravity, opcionalmente puxa
    segredos do Google Cloud Secret Manager (projeto startuzeiro-lab) e constrói o Lakehouse DuckDB.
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
$Tools = @("uv", "git", "agy", "gcloud", "obsidian")
foreach ($t in $Tools) {
    $cmd = Get-Command $t -ErrorAction SilentlyContinue
    if ($cmd) {
        Write-Host "  [OK] $t -> $($cmd.Source)" -ForegroundColor Green
    } else {
        Write-Host "  [AVISO] $t não encontrado no PATH." -ForegroundColor Yellow
    }
}

# 2. Instalar/atualizar Scrapling + navegadores + MCP no Antigravity
if (-not $SkipScrapling) {
    Write-Host "`n--- Instalando Scrapling[all] via uv tool ---" -ForegroundColor Cyan
    uv tool install --python 3.13 --force "scrapling[all]"
    if ($LASTEXITCODE -ne 0) {
        Write-Host "Fallback para Python 3.12..." -ForegroundColor Yellow
        uv tool install --python 3.12 --force "scrapling[all]"
    }
    $scraplingExe = Join-Path $env:USERPROFILE ".local\bin\scrapling.exe"
    $scraplingMcpExe = Join-Path $env:USERPROFILE ".local\bin\scrapling-mcp.exe"
    if (Test-Path $scraplingExe) {
        & $scraplingExe install
    }
    if ((Test-Path $scraplingMcpExe) -and (Get-Command agy -ErrorAction SilentlyContinue)) {
        agy mcp add scrapling $scraplingMcpExe
        Write-Host "  [OK] MCP 'scrapling' registrado no Antigravity." -ForegroundColor Green
    }
}

# 3. Sincronizar segredos do Google Cloud Secret Manager (sem alterar projeto global)
if (-not $SkipSecrets) {
    Write-Host "`n--- Verificando Google Cloud Secret Manager (startuzeiro-lab) ---" -ForegroundColor Cyan
    if (Get-Command gcloud -ErrorAction SilentlyContinue) {
        uv run scripts/setup/sync_secrets.py pull
        if ($LASTEXITCODE -ne 0) {
            Write-Host "  [AVISO] Não foi possível puxar segredos (rode 'gcloud auth login' se necessário)." -ForegroundColor Yellow
        }
    }
}

# 4. Garantir .env a partir de placeholder caso não exista
if (-not (Test-Path (Join-Path $RepoRoot ".env"))) {
    Copy-Item (Join-Path $RepoRoot ".env.example") (Join-Path $RepoRoot ".env")
    Write-Host "  [INFO] .env criado a partir de .env.example (preencha ou use sync_secrets.py pull)." -ForegroundColor Yellow
}

# 5. Construir índice DuckDB Lakehouse
if (-not $SkipLakehouse) {
    Write-Host "`n--- Construindo DuckDB Lakehouse ---" -ForegroundColor Cyan
    uv run scripts/utilitarios/lakehouse_index.py build
}

Write-Host "`n[CONCLUÍDO] Máquina pronta para o Startuzeiro v2! Reinicie a sessão do Antigravity para carregar MCPs/skills/hooks.`n" -ForegroundColor Green
