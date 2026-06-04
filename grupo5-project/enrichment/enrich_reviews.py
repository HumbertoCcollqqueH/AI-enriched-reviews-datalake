import json

# ==========================
# CARGAR REVIEWS
# ==========================

with open("../data/reviews/reviews.json", "r", encoding="utf-8") as f:
    reviews = json.load(f)

enriched_reviews = []

# ==========================
# ENRIQUECIMIENTO LOCAL
# ==========================

for review in reviews:

    rating = review.get("rating", 3)

    # Sentimiento
    if rating >= 4:
        sentiment = "positive"
        urgency = "low"

    elif rating == 3:
        sentiment = "mixed"
        urgency = "medium"

    else:
        sentiment = "negative"
        urgency = "high"

    # Tema simple
    text = review["review_text"].lower()

    if "delivery" in text:
        topic = "delivery"

    elif "price" in text:
        topic = "price"

    elif "quality" in text:
        topic = "quality"

    elif "service" in text:
        topic = "service"

    else:
        topic = "general"

    enriched_reviews.append({
        **review,
        "sentiment": sentiment,
        "topic": topic,
        "summary": review["review_text"][:100],
        "urgency": urgency
    })

# ==========================
# GUARDAR JSON
# ==========================

output_file = "../data/reviews/enriched_reviews.json"

with open(output_file, "w", encoding="utf-8") as f:
    json.dump(
        enriched_reviews,
        f,
        indent=2,
        ensure_ascii=False
    )

print("=" * 40)
print("PROCESS COMPLETED")
print("=" * 40)
print(f"Reviews processed: {len(enriched_reviews)}")
print(f"Output: {output_file}")
print("=" * 40)