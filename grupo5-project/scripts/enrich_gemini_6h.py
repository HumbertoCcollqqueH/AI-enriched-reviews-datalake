import argparse
import json
import os
import re
import sys
import time
import random
import hashlib
import traceback
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "data"
REVIEWS_DIR = DATA_DIR / "reviews"
RUNTIME_DIR = DATA_DIR / "runtime"
RAW_PATH = REVIEWS_DIR / "reviews.json"
ENRICHED_PATH = REVIEWS_DIR / "enriched_reviews.json"
STATUS_PATH = RUNTIME_DIR / "enrichment_status.json"
EVENTS_PATH = RUNTIME_DIR / "enrichment_events.jsonl"
REPORT_PATH = RUNTIME_DIR / "gemini_6h_report.json"

DEFAULT_MODELS = [
    "gemini-3.1-flash-lite",
    "gemini-2.5-flash-lite",
    "gemini-3-flash",
    "gemini-2.5-flash",
    "gemini-3.5-flash",
]

ALLOWED_SENTIMENTS = {"positive", "negative", "mixed", "neutral"}
ALLOWED_URGENCY = {"low", "medium", "high"}


def now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def atomic_write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(path)


def read_json(path: Path, default: Any) -> Any:
    if not path.exists():
        return default
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return default


def load_env() -> None:
    # Carga .env sin depender de python-dotenv; si existe, dotenv tambien puede estar instalado.
    for path in [ROOT.parent / ".env", ROOT / ".env"]:
        if path.exists():
            for raw in path.read_text(encoding="utf-8").splitlines():
                line = raw.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                key, value = line.split("=", 1)
                key = key.strip()
                value = value.strip().strip('"').strip("'")
                if key and key not in os.environ:
                    os.environ[key] = value


def append_event(level: str, message: str, **extra: Any) -> None:
    RUNTIME_DIR.mkdir(parents=True, exist_ok=True)
    event = {"time": now_iso(), "level": level, "message": message}
    event.update(extra)
    with EVENTS_PATH.open("a", encoding="utf-8") as f:
        f.write(json.dumps(event, ensure_ascii=False) + "\n")
    print(f"[{level.upper()}] {message}", flush=True)


def last_events(limit: int = 80) -> List[Dict[str, Any]]:
    if not EVENTS_PATH.exists():
        return []
    lines = EVENTS_PATH.read_text(encoding="utf-8", errors="replace").splitlines()[-limit:]
    out = []
    for line in lines:
        try:
            out.append(json.loads(line))
        except Exception:
            pass
    return out


def review_hash(review: Dict[str, Any]) -> str:
    text = json.dumps(review, ensure_ascii=False, sort_keys=True)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def normalize_provider(row: Dict[str, Any]) -> str:
    values = []
    for key in ["provider", "ai_provider", "enrichment_provider", "model", "llm_model", "source"]:
        if key in row and row[key] is not None:
            values.append(str(row[key]).lower())
    joined = " ".join(values)
    if "gemini" in joined:
        return "gemini"
    if "local" in joined or "fallback" in joined or "rule" in joined:
        return "local"
    if not joined:
        return "legacy_unknown"
    if "unknown" in joined:
        return "legacy_unknown"
    return row.get("provider") or "legacy_unknown"


def is_confirmed_gemini(row: Dict[str, Any]) -> bool:
    return normalize_provider(row) == "gemini"


def normalize_enriched_record(row: Dict[str, Any]) -> Dict[str, Any]:
    row = dict(row)
    provider = normalize_provider(row)
    row["provider"] = provider
    if provider == "gemini" and not str(row.get("model", "")).lower().startswith("gemini"):
        row.setdefault("model", "gemini-unknown")
    if provider == "legacy_unknown":
        row.setdefault("needs_gemini_reprocess", True)
    row.setdefault("processed_at", now_iso())
    return row


def load_dataset() -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    raw = read_json(RAW_PATH, [])
    enriched = read_json(ENRICHED_PATH, [])
    if not isinstance(raw, list):
        raise RuntimeError(f"Dataset raw invalido: {RAW_PATH}")
    if not isinstance(enriched, list):
        enriched = []
    enriched = [normalize_enriched_record(x) for x in enriched if isinstance(x, dict)]
    return raw, enriched


def save_status(**kwargs: Any) -> None:
    current = read_json(STATUS_PATH, {})
    if not isinstance(current, dict):
        current = {}
    current.update(kwargs)
    current["updated_at"] = now_iso()
    current["events_tail"] = last_events(40)
    atomic_write_json(STATUS_PATH, current)


def extract_retry_delay_seconds(err: Exception) -> Optional[float]:
    text = str(err)
    patterns = [
        r"retryDelay['\"]?\s*[:=]\s*['\"]([0-9.]+)s",
        r"Please retry in\s+([0-9.]+)s",
        r"retry in\s+([0-9.]+)s",
    ]
    for pat in patterns:
        m = re.search(pat, text, re.I)
        if m:
            try:
                return max(1.0, float(m.group(1)))
            except Exception:
                pass
    if "RESOURCE_EXHAUSTED" in text or "429" in text:
        return 65.0
    if "UNAVAILABLE" in text or "503" in text:
        return 35.0
    return None


def parse_json_object(text: str) -> Dict[str, Any]:
    text = (text or "").strip()
    text = re.sub(r"^```(?:json)?", "", text, flags=re.I).strip()
    text = re.sub(r"```$", "", text).strip()
    try:
        return json.loads(text)
    except Exception:
        m = re.search(r"\{.*\}", text, re.S)
        if m:
            return json.loads(m.group(0))
        raise


def validate_enrichment(raw_review: Dict[str, Any], payload: Dict[str, Any], model: str) -> Dict[str, Any]:
    sentiment = str(payload.get("sentiment", "neutral")).strip().lower()
    if sentiment not in ALLOWED_SENTIMENTS:
        sentiment = "neutral"
    urgency = str(payload.get("urgency", "low")).strip().lower()
    if urgency not in ALLOWED_URGENCY:
        urgency = "low"
    topic = str(payload.get("main_topic") or payload.get("topic") or "general").strip().lower()
    if not topic:
        topic = "general"
    summary = str(payload.get("summary") or "Review enriched by Gemini.").strip()
    if len(summary) > 260:
        summary = summary[:257].rstrip() + "..."
    return {
        "review_id": raw_review.get("review_id"),
        "product_code": raw_review.get("product_code"),
        "sentiment": sentiment,
        "main_topic": topic,
        "summary": summary,
        "urgency": urgency,
        "provider": "gemini",
        "model": model,
        "processed_at": now_iso(),
        "source_review_hash": review_hash(raw_review),
        "prompt_version": "gemini6h-v1",
        "confidence": payload.get("confidence", None),
        "raw_rating": raw_review.get("rating"),
        "auditable": True,
    }


def make_prompt(review: Dict[str, Any]) -> str:
    return f"""
You are a data-enrichment service for an ecommerce review data lake.
Return ONLY one valid JSON object. No markdown.
Schema:
{{
  "sentiment": "positive|negative|mixed|neutral",
  "main_topic": "packaging|quality|shipping|price|support|general",
  "summary": "short English summary, max 25 words",
  "urgency": "low|medium|high",
  "confidence": number between 0 and 1
}}
Rules:
- Use rating and review_text.
- High urgency if severe complaint, broken product, refund demand, safety issue, or rating <= 2 with strong complaint.
- Mixed if review has both positive and negative points.
Review JSON:
{json.dumps(review, ensure_ascii=False)}
""".strip()


def call_gemini(client: Any, model: str, review: Dict[str, Any]) -> Dict[str, Any]:
    prompt = make_prompt(review)
    resp = client.models.generate_content(model=model, contents=prompt)
    text = getattr(resp, "text", None)
    if not text and hasattr(resp, "candidates"):
        text = str(resp)
    payload = parse_json_object(text or "")
    return validate_enrichment(review, payload, model)


def model_list_from_args(value: str) -> List[str]:
    if not value:
        return DEFAULT_MODELS
    return [m.strip() for m in value.split(",") if m.strip()]


def resolve_available_models(client: Any, requested: List[str]) -> List[str]:
    """Intenta detectar modelos disponibles para evitar perder tiempo con nombres invalidos.
    Si la API no permite listar modelos, usa la lista configurada.
    """
    def add_unique(items: List[str], value: str) -> None:
        value = (value or "").strip()
        if value and value not in items:
            items.append(value)

    try:
        listed = list(client.models.list())
        names: List[str] = []
        for item in listed:
            name = getattr(item, "name", None) or str(item)
            if not isinstance(name, str):
                continue
            clean = name.split("/")[-1].strip()
            if clean:
                names.append(clean)
        available = set(names)
        selected: List[str] = []
        # 1) primero exactos solicitados que si existen.
        for model in requested:
            if model in available:
                add_unique(selected, model)
        # 2) luego cualquier Gemini Flash/Flash Lite disponible; prioriza lite.
        for model in sorted(names, key=lambda x: ("lite" not in x.lower(), x)):
            low = model.lower()
            if "gemini" in low and ("flash" in low or "lite" in low):
                add_unique(selected, model)
        # 3) deja al final los solicitados no detectados; si no existen se marcaran como cooldown largo.
        for model in requested:
            add_unique(selected, model)
        if selected:
            append_event("info", "Modelos Gemini seleccionados", requested=requested, selected=selected[:12], available_count=len(names))
            return selected
        return requested
    except Exception as exc:
        append_event("warn", f"No se pudo listar modelos Gemini; se usara prioridad .env: {exc}")
        return requested


def main() -> int:
    load_env()
    parser = argparse.ArgumentParser(description="Gemini-only 6h enrichment runner for Grupo 5")
    parser.add_argument("--target", type=int, default=int(os.getenv("GEMINI_TARGET_COUNT", "50")))
    parser.add_argument("--max-hours", type=float, default=float(os.getenv("GEMINI_MAX_HOURS", "6")))
    parser.add_argument("--delay-seconds", type=float, default=float(os.getenv("GEMINI_DELAY_SECONDS", "8")))
    parser.add_argument("--models", default=os.getenv("GEMINI_MODEL_PRIORITY", ",".join(DEFAULT_MODELS)))
    parser.add_argument("--retries-per-model", type=int, default=2)
    parser.add_argument("--reset-events", action="store_true")
    parser.add_argument("--force-reprocess-unknown", action="store_true", default=True)
    args = parser.parse_args()

    if args.reset_events and EVENTS_PATH.exists():
        EVENTS_PATH.unlink()

    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    if not api_key or api_key == "PASTE_YOUR_GEMINI_API_KEY_HERE":
        append_event("fail", "Falta GEMINI_API_KEY en .env; no se puede enriquecer con Gemini")
        return 2

    try:
        from google import genai
    except Exception as exc:
        append_event("fail", f"No se pudo importar google-genai: {exc}")
        return 3

    raw, enriched = load_dataset()
    if not raw:
        append_event("fail", f"No hay reviews crudas en {RAW_PATH}")
        return 4

    by_id: Dict[str, Dict[str, Any]] = {str(r.get("review_id")): r for r in enriched if r.get("review_id")}
    raw_by_id: Dict[str, Dict[str, Any]] = {str(r.get("review_id")): r for r in raw if r.get("review_id")}

    # Guardar normalizacion inicial para que el dashboard no muestre provider unknown.
    merged_initial = []
    for rid, rv in raw_by_id.items():
        if rid in by_id:
            merged_initial.append(normalize_enriched_record(by_id[rid]))
        else:
            merged_initial.append({
                "review_id": rid,
                "product_code": rv.get("product_code"),
                "sentiment": "pending",
                "main_topic": "pending",
                "summary": "Pending Gemini enrichment.",
                "urgency": "pending",
                "provider": "pending",
                "processed_at": None,
                "needs_gemini_reprocess": True,
            })
    atomic_write_json(ENRICHED_PATH, merged_initial)

    requested_models = model_list_from_args(args.models)
    client = genai.Client(api_key=api_key)
    models = resolve_available_models(client, requested_models)
    deadline = time.time() + args.max_hours * 3600
    model_available_at: Dict[str, float] = {m: 0.0 for m in models}
    model_stats: Dict[str, Dict[str, Any]] = {m: {"success": 0, "fail": 0, "last_error": None} for m in models}

    append_event("info", "Inicio Gemini 6h", target=args.target, max_hours=args.max_hours, delay_seconds=args.delay_seconds, models=models)

    while time.time() < deadline:
        # Recargar por si hay cambios externos.
        raw, enriched = load_dataset()
        by_id = {str(r.get("review_id")): normalize_enriched_record(r) for r in enriched if r.get("review_id")}
        raw_by_id = {str(r.get("review_id")): r for r in raw if r.get("review_id")}
        gemini_count = sum(1 for r in by_id.values() if is_confirmed_gemini(r))
        total = len(raw_by_id)
        pending_ids = [rid for rid in raw_by_id if not is_confirmed_gemini(by_id.get(rid, {}))]

        save_status(
            running=True,
            mode="gemini_only_6h",
            target=args.target,
            total_reviews=total,
            gemini_confirmed=gemini_count,
            pending_gemini=len(pending_ids),
            local_or_legacy=sum(1 for r in by_id.values() if normalize_provider(r) in {"local", "legacy_unknown"}),
            current_review=None,
            model_stats=model_stats,
            deadline_at=datetime.fromtimestamp(deadline, timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z"),
        )

        if gemini_count >= min(args.target, total):
            append_event("ok", f"Objetivo cumplido: {gemini_count}/{total} confirmadas con Gemini")
            break

        if not pending_ids:
            append_event("ok", "No quedan reviews pendientes")
            break

        progressed = False
        for rid in pending_ids:
            if time.time() >= deadline:
                break
            review = raw_by_id[rid]
            save_status(current_review=rid, running=True)
            success = False
            for model in models:
                if time.time() >= deadline:
                    break
                wait = model_available_at.get(model, 0) - time.time()
                if wait > 0:
                    continue
                for attempt in range(1, args.retries_per_model + 1):
                    if time.time() >= deadline:
                        break
                    try:
                        append_event("info", f"Gemini intentando {rid} con {model} intento {attempt}/{args.retries_per_model}", review_id=rid, model=model)
                        enriched_row = call_gemini(client, model, review)
                        by_id[rid] = enriched_row
                        ordered = []
                        for rrid, raw_row in raw_by_id.items():
                            if rrid in by_id:
                                ordered.append(normalize_enriched_record(by_id[rrid]))
                            else:
                                ordered.append({
                                    "review_id": rrid,
                                    "product_code": raw_row.get("product_code"),
                                    "sentiment": "pending",
                                    "main_topic": "pending",
                                    "summary": "Pending Gemini enrichment.",
                                    "urgency": "pending",
                                    "provider": "pending",
                                    "processed_at": None,
                                    "needs_gemini_reprocess": True,
                                })
                        atomic_write_json(ENRICHED_PATH, ordered)
                        model_stats[model]["success"] += 1
                        model_available_at[model] = time.time() + max(1.0, args.delay_seconds)
                        gemini_count = sum(1 for r in by_id.values() if is_confirmed_gemini(r))
                        append_event("ok", f"Gemini OK {rid}: {gemini_count}/{total}", review_id=rid, model=model, gemini_confirmed=gemini_count)
                        save_status(gemini_confirmed=gemini_count, pending_gemini=max(0, total - gemini_count), current_review=rid, model_stats=model_stats)
                        progressed = True
                        success = True
                        time.sleep(max(0.0, args.delay_seconds))
                        break
                    except KeyboardInterrupt:
                        append_event("warn", "Proceso interrumpido por usuario")
                        raise
                    except Exception as exc:
                        err = str(exc).replace("\n", " ")[:500]
                        model_stats[model]["fail"] += 1
                        model_stats[model]["last_error"] = err
                        retry_delay = extract_retry_delay_seconds(exc)
                        if retry_delay is None:
                            retry_delay = min(180.0, 20.0 * attempt)
                        # Si el modelo esta agotado, no insistir demasiado; rotar a otro modelo.
                        text = str(exc)
                        if "RESOURCE_EXHAUSTED" in text or "429" in text:
                            model_available_at[model] = time.time() + max(60.0, retry_delay)
                        elif "not found" in text.lower() or "not supported" in text.lower() or "invalid" in text.lower():
                            model_available_at[model] = time.time() + 24 * 3600
                        else:
                            model_available_at[model] = time.time() + retry_delay
                        append_event("warn", f"Gemini fallo {rid} con {model}: {err}; cooldown {int(model_available_at[model]-time.time())}s", review_id=rid, model=model, error=err)
                        break
                if success:
                    break
            if not success:
                # No usar fallback local: el objetivo es 50 con Gemini. Dejamos pendiente y esperamos.
                append_event("info", f"{rid} sigue pendiente de Gemini; no se usa fallback local", review_id=rid)

        if not progressed:
            soonest = min(model_available_at.values()) if model_available_at else time.time() + 300
            sleep_for = max(30.0, min(900.0, soonest - time.time()))
            save_status(waiting=True, next_retry_seconds=round(sleep_for, 1), model_stats=model_stats)
            append_event("info", f"Sin modelos disponibles ahora; esperando {int(sleep_for)}s")
            time.sleep(sleep_for)

    raw, enriched = load_dataset()
    by_id = {str(r.get("review_id")): normalize_enriched_record(r) for r in enriched if r.get("review_id")}
    gemini_count = sum(1 for r in by_id.values() if is_confirmed_gemini(r))
    total = len(raw)
    save_status(
        running=False,
        finished_at=now_iso(),
        total_reviews=total,
        gemini_confirmed=gemini_count,
        pending_gemini=max(0, total - gemini_count),
        model_stats=model_stats,
        success=(gemini_count >= min(args.target, total)),
    )
    report = {
        "finished_at": now_iso(),
        "target": args.target,
        "total_reviews": total,
        "gemini_confirmed": gemini_count,
        "pending_gemini": max(0, total - gemini_count),
        "models": models,
        "model_stats": model_stats,
        "note": "No se uso OpenAI ni fallback local para reemplazar pendientes; las pendientes quedan como legacy/local/pending hasta que Gemini tenga cuota.",
    }
    atomic_write_json(REPORT_PATH, report)
    append_event("ok" if report["success"] else "warn", f"Fin Gemini 6h: {gemini_count}/{total} confirmadas con Gemini")
    return 0 if report["success"] else 10


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except KeyboardInterrupt:
        append_event("warn", "Interrumpido manualmente; progreso guardado")
        save_status(running=False, interrupted=True, updated_at=now_iso())
        raise SystemExit(130)
    except Exception as exc:
        append_event("fail", f"Error fatal: {exc}", traceback=traceback.format_exc())
        save_status(running=False, failed=True, error=str(exc), updated_at=now_iso())
        raise