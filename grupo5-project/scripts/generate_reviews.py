from __future__ import annotations

import argparse
import json
import random
from datetime import datetime, timedelta, timezone
from pathlib import Path

PRODUCTS = [
    ("S18_3029", "1999 Yamaha Speed Boat"),
    ("S10_4698", "Harley-Davidson Drag Bike"),
    ("S18_3685", "Porsche Type 356 Roadster"),
    ("S24_2841", "Mercedes-Benz 300SL"),
    ("S12_1108", "2001 Ferrari Enzo"),
    ("S18_1749", "1917 Grand Touring Sedan"),
    ("S32_4289", "1928 Ford Phaeton Deluxe"),
    ("S50_1341", "1930 Buick Marquette Phaeton"),
]

TEMPLATES = [
    (5, "positive", "quality", "The {product} looks excellent and the details are very realistic."),
    (5, "positive", "shipping", "The {product} arrived earlier than expected and in perfect condition."),
    (4, "positive", "quality", "I liked the {product}; the material and paint are good for the price."),
    (4, "mixed", "packaging", "The {product} is beautiful, but the packaging arrived damaged."),
    (3, "mixed", "price", "The {product} is acceptable, although I expected better quality for the price."),
    (3, "neutral", "description", "The {product} matches the description, but nothing really surprised me."),
    (2, "negative", "shipping", "The {product} arrived late and the tracking information was confusing."),
    (2, "negative", "quality", "The {product} has visible defects and feels fragile."),
    (1, "negative", "packaging", "The {product} arrived broken because the package had no protection."),
    (1, "negative", "support", "I requested help for the {product}, but customer support never solved the issue."),
]


def make_review(i: int) -> dict:
    product_code, product_name = random.choice(PRODUCTS)
    rating, _, _, text = random.choice(TEMPLATES)
    base_time = datetime(2026, 5, 29, 8, 0, 0, tzinfo=timezone.utc)
    event_time = base_time + timedelta(minutes=i * 7)
    return {
        "review_id": f"rev-{i:03d}",
        "product_code": product_code,
        "customer_id": 200 + i,
        "rating": rating,
        "review_text": text.format(product=product_name),
        "event_time": event_time.isoformat().replace("+00:00", "Z"),
    }


def load_json(path: Path):
    if not path.exists():
        return None
    try:
        with path.open("r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return None


def write_json(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def write_jsonl(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as f:
        for row in rows:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--count", type=int, default=50)
    parser.add_argument("--keep-existing", action="store_true")
    args = parser.parse_args()

    root = Path(__file__).resolve().parents[1]
    reviews_path = root / "data" / "reviews" / "reviews.json"
    jsonl_path = root / "data" / "sample_reviews.jsonl"

    existing = load_json(reviews_path)
    if args.keep_existing and isinstance(existing, list) and len(existing) >= args.count:
        rows = existing
        print(f"[OK] Se conserva dataset existente: {reviews_path} ({len(rows)} reviews)")
    else:
        random.seed(5)
        rows = [make_review(i) for i in range(1, args.count + 1)]
        write_json(reviews_path, rows)
        print(f"[OK] Dataset generado: {reviews_path} ({len(rows)} reviews)")

    write_jsonl(jsonl_path, rows)
    print(f"[OK] JSONL sincronizado: {jsonl_path}")

    # Validacion minima de contrato raw
    required = {"review_id", "product_code", "customer_id", "rating", "review_text", "event_time"}
    bad = [r.get("review_id", "<sin-id>") for r in rows if not required.issubset(r.keys())]
    if bad:
        raise SystemExit(f"[FAIL] Reviews sin campos obligatorios: {bad[:5]}")
    print("[OK] Contrato raw validado.")


if __name__ == "__main__":
    main()