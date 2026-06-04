import hashlib
import json
import os
import random
import re
import sys
import time
import traceback
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

try:
    from dotenv import load_dotenv
except Exception:
    load_dotenv = None

ROOT = Path(__file__).resolve().parents[1]
if load_dotenv:
    # Cargar .env del proyecto y de la raiz superior, sin pisar variables de entorno ya pasadas por PowerShell.
    load_dotenv(ROOT / ".env", override=False)
    load_dotenv(ROOT.parent / ".env", override=False)

DATA_DIR = Path(os.getenv("DATA_DIR", str(ROOT / "data")))
if not DATA_DIR.is_absolute():
    DATA_DIR = (ROOT / DATA_DIR).resolve()
REVIEWS_FILE = DATA_DIR / "reviews" / "reviews.json"
ENRICHED_FILE = Path(os.getenv("ENRICHED_FILE", str(DATA_DIR / "reviews" / "enriched_reviews.json")))
STATUS_FILE = Path(os.getenv("STATUS_FILE", str(DATA_DIR / "reviews" / "enrichment_status.json")))
EVENTS_FILE = Path(os.getenv("EVENTS_FILE", str(DATA_DIR / "reviews" / "enrichment_events.jsonl")))
for p in (ENRICHED_FILE, STATUS_FILE, EVENTS_FILE):
    p.parent.mkdir(parents=True, exist_ok=True)

AI_PROVIDER = os.getenv("AI_PROVIDER", "auto").strip().lower()
AI_FALLBACK_PROVIDER = os.getenv("AI_FALLBACK_PROVIDER", "local").strip().lower()
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")
OPENAI_MODEL = os.getenv("OPENAI_MODEL", "gpt-5.4-mini")
MAX_RPM = max(1, int(os.getenv("ENRICH_MAX_RPM", "1")))
RETRIES = max(1, int(os.getenv("ENRICH_RETRIES", "5")))
ONLY_MISSING = os.getenv("ENRICH_ONLY_MISSING", "true").strip().lower() not in {"0", "false", "no"}
SAVE_EACH = os.getenv("ENRICH_SAVE_EACH", "1").strip().lower() not in {"0", "false", "no"}
REQUEST_DELAY = 60.0 / float(MAX_RPM)

VALID_SENTIMENTS = {"positive", "negative", "mixed", "neutral"}
VALID_URGENCY = {"low", "medium", "high"}


def now_iso():
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def load_json(path, default):
    if not path.exists():
        return default
    try:
        with path.open("r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return default


def atomic_write_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    with tmp.open("w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    tmp.replace(path)


def append_event(level, message, review_id=None, provider=None):
    event = {
        "time": now_iso(),
        "level": level,
        "message": message,
        "review_id": review_id,
        "provider": provider,
    }
    with EVENTS_FILE.open("a", encoding="utf-8") as f:
        f.write(json.dumps(event, ensure_ascii=False) + "\n")
    print(f"[{level}] {message}", flush=True)


def count_provider(records, provider):
    provider = provider.lower()
    total = 0
    for r in records:
        text = json.dumps(r, ensure_ascii=False).lower()
        p = str(r.get("ai_provider") or r.get("provider") or r.get("enriched_by") or "").lower()
        if provider in p or provider in text:
            total += 1
    return total


def write_status(records, current=None, phase="running", error=None):
    sentiments = Counter(str(r.get("sentiment", "unknown")) for r in records if r.get("sentiment"))
    topics = Counter(str(r.get("main_topic") or r.get("topic") or "unknown") for r in records if (r.get("main_topic") or r.get("topic")))
    status = {
        "phase": phase,
        "updated_at": now_iso(),
        "provider_requested": AI_PROVIDER,
        "fallback_provider": AI_FALLBACK_PROVIDER,
        "gemini_model": GEMINI_MODEL,
        "openai_model": OPENAI_MODEL,
        "max_rpm": MAX_RPM,
        "only_missing": ONLY_MISSING,
        "current_review_id": current,
        "total_records": len(records),
        "gemini_records": count_provider(records, "gemini"),
        "openai_records": count_provider(records, "openai"),
        "local_fallback_records": sum(1 for r in records if str(r.get("ai_provider") or r.get("provider") or "").lower() in {"local", "fallback", "local_fallback"} or str(r.get("processing_status", "")).lower().startswith("fallback")),
        "sentiment_breakdown": dict(sentiments),
        "top_topics": topics.most_common(10),
        "last_error": error,
        "enriched_file": str(ENRICHED_FILE),
        "events_file": str(EVENTS_FILE),
    }
    atomic_write_json(STATUS_FILE, status)


def raw_hash(text):
    return hashlib.sha256((text or "").encode("utf-8")).hexdigest()[:16]


def prompt_for(review):
    return f"""
You are enriching ecommerce product reviews for a data engineering lab.
Return ONLY valid JSON, no markdown, no explanation.

Required schema:
{{
  "sentiment": "positive|negative|mixed|neutral",
  "main_topic": "short topic such as packaging, shipping, quality, price, product_design, customer_service",
  "summary": "one short English sentence",
  "urgency": "low|medium|high",
  "confidence": 0.0
}}

Review:
review_id: {review.get('review_id')}
product_code: {review.get('product_code')}
rating: {review.get('rating')}
review_text: {review.get('review_text')}
""".strip()


def extract_json(text):
    if text is None:
        raise ValueError("empty response")
    text = str(text).strip()
    text = re.sub(r"^```(?:json)?", "", text, flags=re.IGNORECASE).strip()
    text = re.sub(r"```$", "", text).strip()
    start = text.find("{")
    end = text.rfind("}")
    if start >= 0 and end > start:
        text = text[start : end + 1]
    data = json.loads(text)
    return data


def normalize_ai_result(review, data, provider, model, status="ok"):
    sentiment = str(data.get("sentiment", "neutral")).strip().lower()
    urgency = str(data.get("urgency", "low")).strip().lower()
    if sentiment not in VALID_SENTIMENTS:
        sentiment = "neutral"
    if urgency not in VALID_URGENCY:
        urgency = "low"
    topic = str(data.get("main_topic") or data.get("topic") or "general").strip().lower().replace(" ", "_")
    summary = str(data.get("summary") or "Review processed.").strip()
    try:
        confidence = float(data.get("confidence", 0.75))
    except Exception:
        confidence = 0.75
    confidence = max(0.0, min(1.0, confidence))
    return {
        "review_id": review.get("review_id"),
        "product_code": review.get("product_code"),
        "customer_id": review.get("customer_id"),
        "rating": review.get("rating"),
        "review_text": review.get("review_text"),
        "event_time": review.get("event_time"),
        "sentiment": sentiment,
        "main_topic": topic,
        "summary": summary,
        "urgency": urgency,
        "confidence": confidence,
        "ai_provider": provider,
        "provider": provider,
        "model": model,
        "processing_status": status,
        "processed_at": now_iso(),
        "prompt_version": "v2_live_dashboard",
        "raw_text_hash": raw_hash(review.get("review_text", "")),
    }


def local_fallback(review, reason="fallback"):
    text = (review.get("review_text") or "").lower()
    rating = int(review.get("rating") or 0)
    if rating >= 4 and not any(w in text for w in ["damaged", "broken", "late", "bad", "poor", "wrong"]):
        sentiment = "positive"
    elif rating <= 2:
        sentiment = "negative"
    elif any(w in text for w in ["but", "however", "damaged", "late", "packaging"]):
        sentiment = "mixed"
    else:
        sentiment = "neutral"

    topic_rules = [
        ("packaging", ["package", "packaging", "box", "damaged"]),
        ("shipping", ["shipping", "delivery", "late", "arrived"]),
        ("quality", ["quality", "durable", "broken", "defect"]),
        ("price", ["price", "expensive", "cheap", "value"]),
        ("product_design", ["design", "model", "looks", "beautiful", "detail"]),
        ("customer_service", ["service", "support", "refund", "return"]),
    ]
    topic = "general"
    for candidate, words in topic_rules:
        if any(w in text for w in words):
            topic = candidate
            break

    urgency = "high" if any(w in text for w in ["broken", "refund", "angry", "terrible"]) or rating <= 1 else "medium" if sentiment in {"negative", "mixed"} else "low"
    summary = f"Customer review about {topic.replace('_', ' ')} with {sentiment} sentiment."
    return normalize_ai_result(review, {"sentiment": sentiment, "main_topic": topic, "summary": summary, "urgency": urgency, "confidence": 0.55}, "local", "rule_based_v2", reason)


def retry_delay_from_error(err, attempt):
    msg = str(err)
    m = re.search(r"retryDelay'?:\s*'?(\d+(?:\.\d+)?)s", msg)
    if m:
        return max(1.0, float(m.group(1)) + 2.0)
    m = re.search(r"Please retry in\s+(\d+(?:\.\d+)?)s", msg)
    if m:
        return max(1.0, float(m.group(1)) + 2.0)
    return min(90.0, (2 ** attempt) * 8.0 + random.uniform(1.0, 5.0))


def call_gemini(review):
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    if not api_key or api_key.startswith("PASTE_"):
        raise RuntimeError("GEMINI_API_KEY no configurada")
    try:
        from google import genai
    except Exception as e:
        raise RuntimeError(f"google-genai no instalado: {e}")
    client = genai.Client(api_key=api_key)
    resp = client.models.generate_content(model=GEMINI_MODEL, contents=prompt_for(review))
    text = getattr(resp, "text", None)
    data = extract_json(text)
    return normalize_ai_result(review, data, "gemini", GEMINI_MODEL)


def call_openai(review):
    api_key = os.getenv("OPENAI_API_KEY", "").strip()
    if not api_key or api_key.startswith("PASTE_"):
        raise RuntimeError("OPENAI_API_KEY no configurada")
    try:
        from openai import OpenAI
    except Exception as e:
        raise RuntimeError(f"openai no instalado: {e}")
    client = OpenAI(api_key=api_key)
    resp = client.responses.create(model=OPENAI_MODEL, input=prompt_for(review))
    text = getattr(resp, "output_text", None)
    data = extract_json(text)
    return normalize_ai_result(review, data, "openai", OPENAI_MODEL)


def providers_to_try():
    if AI_PROVIDER == "gemini":
        return ["gemini", AI_FALLBACK_PROVIDER]
    if AI_PROVIDER == "openai":
        return ["openai", AI_FALLBACK_PROVIDER]
    if AI_PROVIDER == "local":
        return ["local"]
    # auto
    order = []
    if os.getenv("GEMINI_API_KEY", "").strip() and not os.getenv("GEMINI_API_KEY", "").strip().startswith("PASTE_"):
        order.append("gemini")
    if os.getenv("OPENAI_API_KEY", "").strip() and not os.getenv("OPENAI_API_KEY", "").strip().startswith("PASTE_"):
        order.append("openai")
    order.append("local")
    return order


def enrich_one(review):
    errors = []
    for provider in providers_to_try():
        if provider in {"", "none"}:
            continue
        if provider == "local":
            return local_fallback(review, reason="fallback_local")
        for attempt in range(1, RETRIES + 1):
            try:
                if provider == "gemini":
                    return call_gemini(review)
                if provider == "openai":
                    return call_openai(review)
                raise RuntimeError(f"Proveedor no soportado: {provider}")
            except Exception as e:
                msg = f"{provider} fallo para {review.get('review_id')} intento {attempt}/{RETRIES}: {str(e)[:260]}"
                errors.append(msg)
                append_event("WARN", msg, review.get("review_id"), provider)
                # 429/503: esperar mas; otros errores tambien hacen backoff corto.
                if attempt < RETRIES:
                    delay = retry_delay_from_error(e, attempt)
                    append_event("INFO", f"Esperando {delay:.1f}s antes de reintentar", review.get("review_id"), provider)
                    time.sleep(delay)
        append_event("WARN", f"Proveedor {provider} agotado para {review.get('review_id')}; probando fallback", review.get("review_id"), provider)
    return local_fallback(review, reason="fallback_after_ai_error")


def existing_is_external_ai(record):
    p = str(record.get("ai_provider") or record.get("provider") or record.get("enriched_by") or "").lower()
    return p in {"gemini", "openai"} or "gemini" in json.dumps(record).lower() or "openai" in json.dumps(record).lower()


def main():
    if not REVIEWS_FILE.exists():
        raise FileNotFoundError(f"No existe dataset raw: {REVIEWS_FILE}")
    reviews = load_json(REVIEWS_FILE, [])
    existing = load_json(ENRICHED_FILE, [])
    existing_by_id = {r.get("review_id"): r for r in existing if isinstance(r, dict)}

    append_event("INFO", f"Iniciando enrichment live: provider={AI_PROVIDER}, fallback={AI_FALLBACK_PROVIDER}, max_rpm={MAX_RPM}, only_missing={ONLY_MISSING}")
    records = []
    last_call = 0.0

    for idx, review in enumerate(reviews, start=1):
        rid = review.get("review_id")
        current_existing = existing_by_id.get(rid)
        if ONLY_MISSING and current_existing and existing_is_external_ai(current_existing):
            records.append(current_existing)
            msg = f"KEEP {rid}: ya tenia IA externa ({idx}/{len(reviews)})"
            append_event("KEEP", msg, rid, current_existing.get("ai_provider") or current_existing.get("provider"))
            write_status(records + [r for r in existing if r.get("review_id") not in {x.get("review_id") for x in records}], current=rid)
            continue

        # Mantener ritmo entre llamadas a IA; local no lo necesita, pero se usa para no saturar.
        elapsed = time.time() - last_call
        if last_call > 0 and elapsed < REQUEST_DELAY and AI_PROVIDER != "local":
            sleep_for = REQUEST_DELAY - elapsed
            append_event("INFO", f"Rate limit local: esperando {sleep_for:.1f}s", rid)
            time.sleep(sleep_for)

        write_status(records, current=rid)
        result = enrich_one(review)
        last_call = time.time()
        records.append(result)
        existing_by_id[rid] = result
        provider = result.get("ai_provider", "unknown")
        append_event("OK" if provider != "local" else "FALLBACK", f"{provider} {rid}: {count_provider(records, provider)}/{len(reviews)}", rid, provider)

        # Guardar incremental para dashboard live.
        merged = []
        processed_ids = set()
        for rv in reviews:
            rrid = rv.get("review_id")
            if rrid in existing_by_id:
                merged.append(existing_by_id[rrid])
                processed_ids.add(rrid)
        for old in existing:
            if old.get("review_id") not in processed_ids:
                merged.append(old)
        if SAVE_EACH:
            atomic_write_json(ENRICHED_FILE, merged)
            write_status(merged, current=rid)

    final = []
    for rv in reviews:
        rid = rv.get("review_id")
        if rid in existing_by_id:
            final.append(existing_by_id[rid])
    atomic_write_json(ENRICHED_FILE, final)
    write_status(final, phase="done")
    append_event("OK", f"Enrichment terminado. total={len(final)}, gemini={count_provider(final, 'gemini')}, openai={count_provider(final, 'openai')}, local={count_provider(final, 'local')}")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        append_event("WARN", "Proceso interrumpido por el usuario")
        records = load_json(ENRICHED_FILE, [])
        write_status(records, phase="stopped", error="KeyboardInterrupt")
        raise
    except Exception as exc:
        append_event("FAIL", f"Error fatal: {exc}")
        traceback.print_exc()
        records = load_json(ENRICHED_FILE, [])
        write_status(records, phase="failed", error=str(exc))
        sys.exit(1)
