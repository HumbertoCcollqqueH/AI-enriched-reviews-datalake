param(
    [string]$ProjectRoot = (Get-Location).Path,
    [int]$ApiPort = 8020,
    [switch]$NoDockerBuild
)

$ErrorActionPreference = "Stop"

function Write-Info($msg) { Write-Host "[INFO] $msg" -ForegroundColor Cyan }
function Write-Ok($msg)   { Write-Host "[ OK ] $msg" -ForegroundColor Green }
function Write-Warn($msg) { Write-Host "[WARN] $msg" -ForegroundColor Yellow }
function Write-Fail($msg) { Write-Host "[FAIL] $msg" -ForegroundColor Red }

function Ensure-Dir($path) {
    if (-not (Test-Path $path)) { New-Item -ItemType Directory -Path $path -Force | Out-Null }
}

function Write-Utf8($path, $content) {
    $dir = Split-Path -Parent $path
    Ensure-Dir $dir
    [System.IO.File]::WriteAllText($path, $content, [System.Text.UTF8Encoding]::new($false))
    Write-Ok "Archivo escrito: $path"
}

# Detectar raiz real
$rootName = Split-Path -Leaf $ProjectRoot
if ($rootName -eq "grupo5-project") {
    $Grupo5Root = (Resolve-Path $ProjectRoot).Path
    $ProjectRoot = (Split-Path -Parent $Grupo5Root)
} else {
    $ProjectRoot = (Resolve-Path $ProjectRoot).Path
    $Grupo5Root = Join-Path $ProjectRoot "grupo5-project"
}

if (-not (Test-Path $Grupo5Root)) {
    throw "No existe grupo5-project en: $Grupo5Root"
}

Write-Info "ProjectRoot: $ProjectRoot"
Write-Info "Grupo5Root : $Grupo5Root"

$stamp = Get-Date -Format "yyyyMMdd_HHmmss"
$BackupRoot = Join-Path $ProjectRoot "_backup_fix_dashboard_visual_$stamp"
Ensure-Dir $BackupRoot
Write-Info "Backup: $BackupRoot"

function Backup-Relative($rel) {
    $src = Join-Path $Grupo5Root $rel
    if (Test-Path $src) {
        $dst = Join-Path $BackupRoot $rel
        Ensure-Dir (Split-Path -Parent $dst)
        Copy-Item $src $dst -Force
        Write-Ok "Backup: $rel"
    }
}

Backup-Relative "reviews_api\app\main.py"
Backup-Relative "reviews_api\requirements.txt"
Backup-Relative "docker-compose.grupo5.yml"
Backup-Relative "data\runtime\enrichment_status.json"
Backup-Relative "data\runtime\enrichment_events.jsonl"

# Rutas de datos
$dataDir = Join-Path $Grupo5Root "data"
$reviewsDir = Join-Path $dataDir "reviews"
$runtimeDir = Join-Path $dataDir "runtime"
Ensure-Dir $reviewsDir
Ensure-Dir $runtimeDir

$rawPath = Join-Path $reviewsDir "reviews.json"
$enrichedPath = Join-Path $reviewsDir "enriched_reviews.json"
$statusPath = Join-Path $runtimeDir "enrichment_status.json"
$eventsPath = Join-Path $runtimeDir "enrichment_events.jsonl"

if (-not (Test-Path $enrichedPath)) {
    throw "No existe enriched_reviews.json: $enrichedPath"
}

# Normalizar status: quitar failed=True cuando success=True y error='success'
try {
    $enriched = Get-Content $enrichedPath -Raw -Encoding UTF8 | ConvertFrom-Json
    $total = @($enriched).Count
    $gemini = 0
    foreach ($r in @($enriched)) {
        $provider = ""
        $model = ""
        if ($null -ne $r.provider) { $provider = [string]$r.provider }
        if ($null -ne $r.model) { $model = [string]$r.model }
        if ($provider.ToLower() -eq "gemini" -or $model.ToLower().Contains("gemini")) { $gemini++ }
    }
    $pending = [Math]::Max(0, $total - $gemini)
    $statusObj = [ordered]@{
        running = $false
        mode = "gemini_only_6h"
        target = 50
        total_reviews = $total
        gemini_confirmed = $gemini
        pending_gemini = $pending
        local_or_legacy = $pending
        current_review = ""
        updated_at = (Get-Date).ToUniversalTime().ToString("o")
        finished_at = (Get-Date).ToUniversalTime().ToString("o")
        success = ($gemini -ge 50)
        failed = $false
        error = ""
    }
    $statusObj | ConvertTo-Json -Depth 8 | Set-Content $statusPath -Encoding UTF8
    Add-Content $eventsPath ('{"time":"' + (Get-Date).ToUniversalTime().ToString("o") + '","level":"ok","message":"Dashboard corregido; API detecta ' + $gemini + '/' + $total + ' reviews Gemini"}') -Encoding UTF8
    Write-Ok "Status runtime normalizado: Gemini $gemini/$total"
} catch {
    Write-Warn "No pude normalizar status automáticamente: $($_.Exception.Message)"
}

# Requirements de API, sin OpenAI
$requirements = @'
fastapi>=0.111.0
uvicorn[standard]>=0.30.0
pydantic>=2.7.0
'@
Write-Utf8 (Join-Path $Grupo5Root "reviews_api\requirements.txt") $requirements

# FastAPI robusto + dashboard visual real
$mainPy = @'
from __future__ import annotations

import json
import os
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from fastapi import FastAPI
from fastapi.responses import HTMLResponse, JSONResponse

app = FastAPI(title="Grupo 5 - Data Lake de Reviews con IA", version="2.0.0")


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def choose_data_dir() -> Path:
    here = Path(__file__).resolve()
    candidates = []
    env = os.getenv("DATA_DIR")
    if env:
        candidates.append(Path(env))
    candidates.extend([
        Path("/app/data"),
        here.parents[2] / "data" if len(here.parents) >= 3 else Path("data"),
        Path.cwd() / "data",
        Path.cwd().parent / "data",
    ])
    for c in candidates:
        try:
            if (c / "reviews" / "enriched_reviews.json").exists() or (c / "reviews").exists():
                return c
        except Exception:
            pass
    return candidates[0] if candidates else Path("data")


DATA_DIR = choose_data_dir()
RAW_PATH = DATA_DIR / "reviews" / "reviews.json"
ENRICHED_PATH = DATA_DIR / "reviews" / "enriched_reviews.json"
STATUS_PATH = DATA_DIR / "runtime" / "enrichment_status.json"
EVENTS_PATH = DATA_DIR / "runtime" / "enrichment_events.jsonl"


def read_json(path: Path, default: Any) -> Any:
    try:
        if not path.exists():
            return default
        with path.open("r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return default


def read_reviews() -> list[dict[str, Any]]:
    data = read_json(ENRICHED_PATH, [])
    if isinstance(data, list):
        return [x for x in data if isinstance(x, dict)]
    return []


def read_raw_reviews() -> list[dict[str, Any]]:
    data = read_json(RAW_PATH, [])
    if isinstance(data, list):
        return [x for x in data if isinstance(x, dict)]
    return []


def normalize_provider(row: dict[str, Any]) -> str:
    provider = str(row.get("provider") or row.get("ai_provider") or "").strip().lower()
    model = str(row.get("model") or "").strip().lower()
    summary = str(row.get("summary") or "").strip().lower()
    if provider == "gemini" or "gemini" in model:
        return "gemini"
    if provider in {"local", "fallback", "fallback_local"}:
        return "local"
    if provider in {"pending", "pendiente"}:
        return "pending"
    if summary.startswith("customer review about"):
        return "local"
    return "legacy_unknown"


def attach_normalized(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for r in rows:
        x = dict(r)
        x["provider_normalized"] = normalize_provider(x)
        if not x.get("provider") or str(x.get("provider")).lower() == "unknown":
            if x["provider_normalized"] == "gemini":
                x["provider"] = "gemini"
            else:
                x["provider"] = x["provider_normalized"]
        out.append(x)
    return out


def read_events(limit: int = 80) -> list[dict[str, Any]]:
    if not EVENTS_PATH.exists():
        return []
    lines = EVENTS_PATH.read_text(encoding="utf-8", errors="ignore").splitlines()[-limit:]
    events: list[dict[str, Any]] = []
    for line in lines:
        line = line.strip()
        if not line:
            continue
        try:
            obj = json.loads(line)
            if isinstance(obj, dict):
                events.append(obj)
        except Exception:
            events.append({"time": "", "level": "info", "message": line})
    return events[-limit:]


def read_status() -> dict[str, Any]:
    status = read_json(STATUS_PATH, {})
    if not isinstance(status, dict):
        status = {}
    # limpiar bug viejo: failed=True con error='success'
    if status.get("success") is True and str(status.get("error", "")).lower() == "success":
        status["failed"] = False
        status["error"] = ""
    return status


def dashboard_payload() -> dict[str, Any]:
    raw = read_raw_reviews()
    rows = attach_normalized(read_reviews())
    total = len(raw) if raw else len(rows)
    enriched_rows = len(rows)
    providers = Counter([r.get("provider_normalized", "legacy_unknown") for r in rows])
    gemini_confirmed = providers.get("gemini", 0)
    local = providers.get("local", 0)
    legacy_unknown = providers.get("legacy_unknown", 0)
    pending_rows = providers.get("pending", 0)
    pending_gemini = max(0, total - gemini_confirmed)
    sentiments = Counter([str(r.get("sentiment", "unknown")) for r in rows if r.get("sentiment")])
    topics = Counter([str(r.get("main_topic", "unknown")) for r in rows if r.get("main_topic")])
    products = Counter([str(r.get("product_code", "unknown")) for r in rows if r.get("product_code")])
    model_counts = Counter([str(r.get("model", "unknown")) for r in rows if r.get("model")])
    status = read_status()
    status.setdefault("running", False)
    status.setdefault("success", gemini_confirmed >= total and total > 0)
    status.setdefault("failed", False)
    status.setdefault("error", "")
    status["total_reviews"] = total
    status["gemini_confirmed"] = gemini_confirmed
    status["pending_gemini"] = pending_gemini
    return {
        "generated_at": now_iso(),
        "total_reviews": total,
        "enriched_rows": enriched_rows,
        "gemini_confirmed": gemini_confirmed,
        "pending_gemini": pending_gemini,
        "local": local,
        "legacy_unknown": legacy_unknown,
        "pending_rows": pending_rows,
        "provider_counts": dict(providers),
        "sentiment_breakdown": dict(sentiments),
        "top_topics": [{"topic": k, "count": v} for k, v in topics.most_common(10)],
        "products": sorted(products.keys()),
        "product_counts": dict(products),
        "model_counts": dict(model_counts),
        "status": status,
        "events": read_events(80),
        "reviews": rows,
        "paths": {
            "data_dir": str(DATA_DIR),
            "raw_path": str(RAW_PATH),
            "enriched_path": str(ENRICHED_PATH),
            "status_path": str(STATUS_PATH),
            "events_path": str(EVENTS_PATH),
            "raw_exists": RAW_PATH.exists(),
            "enriched_exists": ENRICHED_PATH.exists(),
            "status_exists": STATUS_PATH.exists(),
            "events_exists": EVENTS_PATH.exists(),
        },
    }


@app.get("/health")
def health() -> dict[str, Any]:
    p = dashboard_payload()
    return {
        "status": "ok",
        "service": "grupo5-reviews-api",
        "total_reviews": p["total_reviews"],
        "gemini_confirmed": p["gemini_confirmed"],
        "pending_gemini": p["pending_gemini"],
        "data_dir": str(DATA_DIR),
    }


@app.get("/api/dashboard")
def api_dashboard() -> JSONResponse:
    return JSONResponse(dashboard_payload(), headers={"Cache-Control": "no-store, no-cache, must-revalidate, max-age=0"})


@app.get("/debug/paths")
def debug_paths() -> dict[str, Any]:
    return dashboard_payload()["paths"]


@app.get("/reviews/product/{product_code}")
def reviews_by_product(product_code: str) -> dict[str, Any]:
    rows = [r for r in attach_normalized(read_reviews()) if str(r.get("product_code")) == product_code]
    sentiments = Counter([str(r.get("sentiment", "unknown")) for r in rows])
    topics = Counter([str(r.get("main_topic", "unknown")) for r in rows])
    return {
        "product_code": product_code,
        "review_count": len(rows),
        "sentiment_breakdown": dict(sentiments),
        "top_topics": [k for k, _ in topics.most_common(5)],
        "reviews": rows,
    }


@app.get("/reviews/sentiment/{sentiment}")
def reviews_by_sentiment(sentiment: str) -> dict[str, Any]:
    rows = [r for r in attach_normalized(read_reviews()) if str(r.get("sentiment", "")).lower() == sentiment.lower()]
    return {"sentiment": sentiment, "review_count": len(rows), "reviews": rows}


@app.get("/reviews/topics")
def reviews_topics() -> dict[str, Any]:
    rows = attach_normalized(read_reviews())
    topics = Counter([str(r.get("main_topic", "unknown")) for r in rows if r.get("main_topic")])
    return {"topic_count": len(topics), "topics": [{"topic": k, "count": v} for k, v in topics.most_common()]}


@app.get("/reviews/summary/{review_id}")
def review_summary(review_id: str) -> dict[str, Any]:
    for r in attach_normalized(read_reviews()):
        if str(r.get("review_id")) == review_id:
            return r
    return {"review_id": review_id, "found": False}


DASHBOARD_HTML = r"""
<!doctype html>
<html lang="es">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <meta http-equiv="Cache-Control" content="no-store, no-cache, must-revalidate, max-age=0">
  <meta http-equiv="Pragma" content="no-cache">
  <meta http-equiv="Expires" content="0">
  <title>Grupo 5 - Data Lake de Reviews con IA</title>
  <style>
    :root{--bg:#f3f6fb;--ink:#0f172a;--muted:#64748b;--card:#fff;--line:#e2e8f0;--dark:#0f172a;--green:#16a34a;--red:#dc2626;--amber:#d97706;--blue:#2563eb;}
    *{box-sizing:border-box} body{margin:0;font-family:Arial,Helvetica,sans-serif;background:var(--bg);color:var(--ink)}
    header{background:#111827;color:white;padding:26px 30px} header h1{margin:0 0 10px;font-size:26px} header p{margin:0;font-size:14px}
    main{padding:20px 26px 40px}.grid{display:grid;grid-template-columns:repeat(5,1fr);gap:12px}.grid2{display:grid;grid-template-columns:1fr 1fr 1fr;gap:12px}.gridEvents{display:grid;grid-template-columns:1fr 1fr;gap:12px}
    .card{background:var(--card);border-radius:12px;padding:16px;box-shadow:0 8px 20px rgba(15,23,42,.08);border:1px solid #edf2f7}.label{font-size:12px;color:#334155}.num{font-size:28px;font-weight:800;margin-top:12px}.green{color:var(--green)}.red{color:var(--red)}.amber{color:var(--amber)}.blue{color:var(--blue)}
    .progressWrap{height:14px;background:#e2e8f0;border-radius:999px;overflow:hidden}.progress{height:100%;background:linear-gradient(90deg,#22c55e,#16a34a);width:0%;transition:width .5s}.sub{font-size:12px;color:var(--muted);margin-top:8px}.section{margin-top:12px} h2{font-size:18px;margin:0 0 12px}.pill{display:inline-block;margin:4px 6px 4px 0;padding:6px 10px;background:#e0f2fe;border-radius:999px;font-size:13px}.terminal{background:#020617;color:#e2e8f0;border-radius:9px;padding:12px;min-height:120px;max-height:240px;overflow:auto;font-family:Consolas,monospace;font-size:12px}.ok{color:#86efac}.fail{color:#fca5a5}.warn{color:#fde68a}.info{color:#93c5fd}
    table{width:100%;border-collapse:collapse;background:#fff;border-radius:12px;overflow:hidden;box-shadow:0 8px 20px rgba(15,23,42,.08)}th,td{text-align:left;padding:10px;border-bottom:1px solid #e5e7eb;font-size:13px}th{background:#f8fafc}.badge{padding:4px 8px;border-radius:999px;font-size:12px;font-weight:bold}.badge.gemini{background:#dcfce7;color:#166534}.badge.local,.badge.legacy_unknown,.badge.pending{background:#fee2e2;color:#991b1b}.small{font-size:12px;color:#64748b}.errorBox{display:none;background:#fee2e2;color:#991b1b;padding:12px;border-radius:10px;margin:12px 0;white-space:pre-wrap}a{color:#2563eb}
    @media(max-width:1000px){.grid{grid-template-columns:1fr 1fr}.grid2,.gridEvents{grid-template-columns:1fr}}@media(max-width:650px){.grid{grid-template-columns:1fr}}
  </style>
</head>
<body>
<header>
  <h1>Grupo 5 - Data Lake de Reviews con IA</h1>
  <p>Dashboard en vivo: MinIO + Gemini + FastAPI. No usa OpenAI. La API consulta datos enriquecidos ya procesados.</p>
</header>
<main>
  <div id="err" class="errorBox"></div>
  <section class="grid">
    <div class="card"><div class="label">Total reviews crudas</div><div id="total" class="num">...</div></div>
    <div class="card"><div class="label">Gemini confirmadas</div><div id="gemini" class="num green">...</div></div>
    <div class="card"><div class="label">Pendientes Gemini</div><div id="pending" class="num red">...</div></div>
    <div class="card"><div class="label">Legacy/local</div><div id="legacy" class="num amber">...</div></div>
    <div class="card"><div class="label">Productos</div><div id="products" class="num blue">...</div></div>
  </section>
  <section class="card section">
    <h2>Progreso Gemini</h2><div class="progressWrap"><div id="bar" class="progress"></div></div><div id="progressText" class="sub">Cargando...</div>
  </section>
  <section class="grid2 section">
    <div class="card"><h2>Sentimientos</h2><div id="sentiments"></div></div>
    <div class="card"><h2>Temas principales</h2><div id="topics"></div></div>
    <div class="card"><h2>Endpoints</h2><p><a href="/docs">Swagger /docs</a></p><p><a href="/health">/health</a></p><p><a href="/debug/paths">/debug/paths</a></p><p><a href="/reviews/topics">/reviews/topics</a></p><p><a href="/api/dashboard">/api/dashboard</a></p></div>
  </section>
  <section class="gridEvents section">
    <div class="card"><h2>Eventos en vivo</h2><div id="events" class="terminal">Cargando...</div></div>
    <div class="card"><h2>Modelos Gemini</h2><div id="models" class="terminal">Cargando...</div></div>
  </section>
  <section class="section"><h2>Reviews enriquecidas</h2><div style="overflow:auto"><table><thead><tr><th>ID</th><th>Producto</th><th>Sentimiento</th><th>Tema</th><th>Urgencia</th><th>Proveedor</th><th>Modelo</th><th>Resumen</th></tr></thead><tbody id="rows"><tr><td colspan="8">Cargando...</td></tr></tbody></table></div></section>
</main>
<script>
const $ = (id)=>document.getElementById(id);
function esc(v){return String(v ?? '').replace(/[&<>"]/g, s => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[s]));}
function asObjEntries(o){return Object.entries(o || {}).sort((a,b)=>b[1]-a[1]);}
function renderPills(el, items, key='topic'){ el.innerHTML = items.length ? items.map(x=>`<span class="pill">${esc(x[key] ?? x[0])}: <b>${esc(x.count ?? x[1])}</b></span>`).join('') : '<span class="small">Sin datos</span>'; }
async function loadDash(){
  try{
    const res = await fetch('/api/dashboard?ts=' + Date.now(), {cache:'no-store'});
    if(!res.ok) throw new Error('HTTP '+res.status+' '+await res.text());
    const d = await res.json();
    $('err').style.display='none';
    $('total').textContent = d.total_reviews ?? 0;
    $('gemini').textContent = d.gemini_confirmed ?? 0;
    $('pending').textContent = d.pending_gemini ?? 0;
    $('legacy').textContent = (d.local ?? 0) + (d.legacy_unknown ?? 0) + (d.pending_rows ?? 0);
    $('products').textContent = (d.products || []).length;
    const pct = d.total_reviews ? Math.round((d.gemini_confirmed/d.total_reviews)*100) : 0;
    $('bar').style.width = pct + '%';
    $('progressText').textContent = `${d.gemini_confirmed}/${d.total_reviews} confirmadas con Gemini (${pct}%). Actualizado: ${new Date().toLocaleTimeString()}`;
    renderPills($('sentiments'), asObjEntries(d.sentiment_breakdown || {}), 0);
    renderPills($('topics'), d.top_topics || [], 'topic');
    const events = (d.events || []).slice(-25).reverse();
    $('events').innerHTML = events.length ? events.map(e=>`<div class="${esc(e.level||'info')}">[${esc(e.time||'')}] ${esc(e.level||'info').toUpperCase()} - ${esc(e.message||'')}</div>`).join('') : '<span class="small">Sin eventos</span>';
    const models = asObjEntries(d.model_counts || {});
    $('models').innerHTML = models.length ? models.map(([m,c])=>`<div class="ok">${esc(m)}: ${esc(c)}</div>`).join('') : '<span class="small">Sin modelos</span>';
    const rows = d.reviews || [];
    $('rows').innerHTML = rows.length ? rows.map(r=>`<tr><td>${esc(r.review_id)}</td><td>${esc(r.product_code)}</td><td>${esc(r.sentiment)}</td><td>${esc(r.main_topic)}</td><td>${esc(r.urgency)}</td><td><span class="badge ${esc(r.provider_normalized)}">${esc(r.provider_normalized)}</span></td><td>${esc(r.model)}</td><td>${esc(r.summary)}</td></tr>`).join('') : '<tr><td colspan="8">Sin reviews. Revisa /debug/paths.</td></tr>';
  } catch(e){
    $('err').style.display='block'; $('err').textContent = 'Error cargando /api/dashboard:\n' + e.message;
    console.error(e);
  }
}
loadDash(); setInterval(loadDash, 2000);
</script>
</body>
</html>
"""


@app.get("/dashboard", response_class=HTMLResponse)
def dashboard() -> HTMLResponse:
    return HTMLResponse(DASHBOARD_HTML, headers={"Cache-Control": "no-store, no-cache, must-revalidate, max-age=0"})


@app.get("/", response_class=HTMLResponse)
def root() -> HTMLResponse:
    return dashboard()
'@
Write-Utf8 (Join-Path $Grupo5Root "reviews_api\app\main.py") $mainPy

# docker-compose con volumen live
$compose = @"
services:
  grupo5-reviews-api:
    build:
      context: ./reviews_api
    container_name: grupo5-reviews-api
    ports:
      - "${ApiPort}:8020"
    environment:
      - DATA_DIR=/app/data
      - PYTHONUNBUFFERED=1
    volumes:
      - ./data:/app/data:rw
    command: uvicorn app.main:app --host 0.0.0.0 --port 8020
"@
Write-Utf8 (Join-Path $Grupo5Root "docker-compose.grupo5.yml") $compose

# Script de verificacion local
$checkPs1 = @'
$ErrorActionPreference = "Stop"
Write-Host "Probando API Grupo 5..." -ForegroundColor Cyan
$health = Invoke-RestMethod http://localhost:8020/health
$dash = Invoke-RestMethod http://localhost:8020/api/dashboard
Write-Host "Health:" -ForegroundColor Green
$health | Format-List
Write-Host "Dashboard resumen:" -ForegroundColor Green
$dash | Select-Object total_reviews,enriched_rows,gemini_confirmed,pending_gemini,local,legacy_unknown,pending_rows | Format-List
Start-Process "http://localhost:8020/dashboard?ts=$(Get-Date -Format yyyyMMddHHmmss)"
'@
Write-Utf8 (Join-Path $Grupo5Root "scripts\check_dashboard.ps1") $checkPs1

# Validar sintaxis Python
Write-Info "Validando sintaxis Python del dashboard..."
$python = Join-Path $Grupo5Root ".venv\Scripts\python.exe"
if (-not (Test-Path $python)) { $python = "python" }
& $python -m py_compile (Join-Path $Grupo5Root "reviews_api\app\main.py")
if ($LASTEXITCODE -ne 0) { throw "main.py no compila" }
Write-Ok "Python compila correctamente"

# Reconstruir Docker
if (-not $NoDockerBuild) {
    Write-Info "Reconstruyendo API Docker con dashboard corregido..."
    Push-Location $Grupo5Root
    try {
        docker compose -f docker-compose.grupo5.yml down
        docker compose -f docker-compose.grupo5.yml up -d --build
    } finally {
        Pop-Location
    }
    Start-Sleep -Seconds 3
    try {
        $health = Invoke-RestMethod "http://localhost:$ApiPort/health"
        $dash = Invoke-RestMethod "http://localhost:$ApiPort/api/dashboard"
        Write-Ok "API OK: total=$($health.total_reviews), gemini=$($health.gemini_confirmed), pendientes=$($health.pending_gemini)"
        Write-Ok "Dashboard API OK: enriched=$($dash.enriched_rows), provider_counts=$($dash.provider_counts | ConvertTo-Json -Compress)"
    } catch {
        Write-Warn "No pude consultar API luego de Docker build: $($_.Exception.Message)"
    }
}

Write-Host ""
Write-Host "============================================================" -ForegroundColor Green
Write-Host " DASHBOARD VISUAL CORREGIDO" -ForegroundColor Green
Write-Host "============================================================" -ForegroundColor Green
Write-Host "Abre con cache-busting:" -ForegroundColor Cyan
Write-Host "  http://localhost:$ApiPort/dashboard?ts=$stamp"
Write-Host ""
Write-Host "Verifica API:" -ForegroundColor Cyan
Write-Host "  Invoke-RestMethod http://localhost:$ApiPort/health"
Write-Host "  Invoke-RestMethod http://localhost:$ApiPort/api/dashboard"
Write-Host ""
Write-Host "Si el navegador aun muestra 0, usa Ctrl+F5 o abre ventana anonima." -ForegroundColor Yellow
Write-Host "============================================================" -ForegroundColor Green
