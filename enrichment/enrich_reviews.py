import json
import os
from dotenv import load_dotenv
import google.generativeai as genai

load_dotenv()

genai.configure(
    api_key=os.getenv("GEMINI_API_KEY")
)

model = genai.GenerativeModel("gemini-1.5-flash")

with open("../data/reviews/reviews.json", "r", encoding="utf-8") as f:
    reviews = json.load(f)

enriched_reviews = []

for review in reviews:

    prompt = f"""
Analyze the following customer review.

Review:
{review['review_text']}

Return ONLY valid JSON:

{{
  "sentiment":"",
  "topic":"",
  "summary":"",
  "urgency":""
}}

Rules:
- sentiment: positive, negative or mixed
- topic: one main topic
- summary: short summary
- urgency: low, medium or high
"""

    response = model.generate_content(prompt)

    try:

        text = response.text.strip()

        if text.startswith("```json"):
            text = text.replace("```json", "")
            text = text.replace("```", "")

        result = json.loads(text)

        enriched_reviews.append({
            **review,
            **result
        })

    except Exception as e:

        print(f"Error in review {review['review_id']}")
        print(e)

print(f"Processed: {len(enriched_reviews)} reviews")

with open(
    "../data/reviews/enriched_reviews.json",
    "w",
    encoding="utf-8"
) as f:

    json.dump(
        enriched_reviews,
        f,
        indent=2,
        ensure_ascii=False
    )

print("Enriched file created")