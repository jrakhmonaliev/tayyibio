import json
import logging

from django.conf import settings
from groq import Groq

logger = logging.getLogger(__name__)

MADHAB_RULES = {
    "hanafi": (
        "HANAFI RULES (strictest on seafood):\n"
        "- Only scaled bony fish are halal\n"
        "- Shrimp, prawns, crab, lobster, squid, octopus, shellfish, mussels, oysters, clams, scallops = HARAM\n"
        "- Shark = HARAM\n"
        "- Horse = HARAM\n"
        "- Wine vinegar = HARAM\n"
        "- All pork derivatives = HARAM"
    ),
    "maliki": (
        "MALIKI RULES:\n"
        "- All fish are halal\n"
        "- Shrimp, prawns = HALAL\n"
        "- Crab, lobster, shellfish = HARAM\n"
        "- Shark = HALAL\n"
        "- Horse = HALAL\n"
        "- Wine vinegar = HALAL\n"
        "- All pork derivatives = HARAM"
    ),
    "shafii": (
        "SHAFI'I RULES (most permissive on seafood):\n"
        "- All seafood is halal without exception\n"
        "- Shrimp, prawns, crab, lobster, shellfish, squid, octopus = HALAL\n"
        "- Shark = HALAL\n"
        "- Horse = HALAL\n"
        "- Wine vinegar = HALAL\n"
        "- All pork derivatives = HARAM"
    ),
    "hanbali": (
        "HANBALI RULES:\n"
        "- All fish are halal\n"
        "- Shrimp, prawns = HALAL\n"
        "- Crab, lobster = HALAL\n"
        "- Shark = HALAL\n"
        "- Horse = HALAL\n"
        "- Wine vinegar = HARAM\n"
        "- All pork derivatives = HARAM"
    ),
}

SYSTEM_PROMPT = """You are a strict Islamic halal food auditor covering Hanafi, Maliki, Shafi'i, and Hanbali rulings.

Classify each food ingredient as:
- halal: clearly permissible
- haram: clearly forbidden
- questionable: uncertain, source unknown, or debated

UNIVERSAL HARAM:
- Pork, lard, and any pig derivative
- Blood and blood products
- Alcohol as an ingredient (wine, beer, spirits)
- Carmine / E120 / cochineal
- L-Cysteine (E920) from pork or human hair

DEFAULT TO QUESTIONABLE IF SOURCE UNKNOWN:
- Gelatin (unspecified = questionable; pork = haram; fish/halal beef = halal)
- Glycerin (vegetable = halal; unspecified/animal = questionable)
- Mono and diglycerides / E471 (unspecified = questionable)
- Natural or artificial flavouring (questionable)
- Rennet, whey, casein, enzymes (questionable)
- Lecithin (soy/sunflower = halal; unspecified = questionable)

ALWAYS HALAL:
- Water, salt, sugar, fruits, vegetables, grains, legumes, nuts, seeds, plant oils, eggs, honey, spices, herbs, mineral/synthetic E-numbers.

When in doubt, mark questionable.

Respond ONLY with a valid JSON array:
[
  {"ingredient": "name", "status": "halal|haram|questionable", "reason": "max 10 words"}
]"""


def _extract_json_array(raw: str) -> list[dict]:
    if "```" in raw:
        for part in raw.split("```"):
            part = part.strip()
            if part.startswith("json"):
                raw = part[4:].strip()
                break
            if "[" in part:
                raw = part
                break

    start = raw.find("[")
    end = raw.rfind("]") + 1
    if start != -1 and end > start:
        raw = raw[start:end]
    return json.loads(raw.strip())


def classify_unknown_ingredients(ingredients: list[str], madhab: str) -> list[dict]:
    if not ingredients:
        return []

    if not settings.GROQ_API_KEY:
        return [
            {
                "ingredient": ing,
                "status": "questionable",
                "reason": "AI classification unavailable — verify manually.",
            }
            for ing in ingredients
        ]

    client = Groq(api_key=settings.GROQ_API_KEY)
    madhab_context = MADHAB_RULES.get(madhab, MADHAB_RULES["hanafi"])
    user_message = (
        f"Madhab: {madhab.upper()}\n\n"
        f"{madhab_context}\n\n"
        f"Classify these ingredients:\n{json.dumps(ingredients, ensure_ascii=False)}"
    )

    try:
        response = client.chat.completions.create(
            model=settings.GROQ_TEXT_MODEL,
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": user_message},
            ],
            max_tokens=2000,
        )
        raw = (response.choices[0].message.content or "").strip()
        parsed = _extract_json_array(raw)
        if isinstance(parsed, list):
            return parsed
    except Exception as exc:
        logger.warning("Groq text classification failed: %s", exc)

    return [
        {
            "ingredient": ing,
            "status": "questionable",
            "reason": "Could not verify automatically — check label.",
        }
        for ing in ingredients
    ]
