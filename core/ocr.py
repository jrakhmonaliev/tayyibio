import base64
import json

from django.conf import settings
from groq import Groq

from .ai_fallback import MADHAB_RULES


def _extract_json_object(raw: str) -> dict:
    if "```" in raw:
        for part in raw.split("```"):
            part = part.strip()
            if part.startswith("json"):
                raw = part[4:].strip()
                break
            if "{" in part:
                raw = part
                break

    start = raw.find("{")
    end = raw.rfind("}") + 1
    if start != -1 and end > start:
        raw = raw[start:end]
    return json.loads(raw.strip())


def extract_and_classify_from_image(image_file, madhab: str) -> dict:
    if not settings.GROQ_API_KEY:
        raise ValueError("GROQ_API_KEY is not configured.")

    client = Groq(api_key=settings.GROQ_API_KEY)

    image_data = image_file.read()
    base64_image = base64.b64encode(image_data).decode("utf-8")

    filename = getattr(image_file, "name", "image.jpg").lower()
    if filename.endswith(".png"):
        media_type = "image/png"
    elif filename.endswith(".webp"):
        media_type = "image/webp"
    else:
        media_type = "image/jpeg"

    madhab_context = MADHAB_RULES.get(madhab, MADHAB_RULES["hanafi"])

    prompt = f"""You are a strict Islamic halal food auditor. Analyze this food product label image.

1. Check for any clearly visible halal certification logo or stamp (MUI, JAKIM, IFANCA, HFA, HMC, ISWA, or explicit "Halal Certified" text).
2. Extract the full ingredient list as written on the label.
3. Classify each ingredient under the {madhab.upper()} madhab:

{madhab_context}

Universal haram: pork/lard/swine, blood, alcohol as ingredient, carmine/E120, L-cysteine/E920 from animal/human source.
Questionable if source unknown: gelatin, glycerin, mono/diglycerides (E471), natural/artificial flavourings, rennet, whey, casein, enzymes, unspecified lecithin, vitamin D3.
Always halal: fruits, vegetables, grains, legumes, nuts, seeds, water, salt, sugar, honey, spices, herbs, plant oils, eggs, mineral/synthetic E-numbers.
When uncertain, mark questionable.

Respond ONLY with valid JSON:
{{
  "has_halal_logo": true or false,
  "halal_logo_name": "certification body name or null",
  "ingredients_text": "full raw ingredient text extracted from label",
  "results": [
    {{"ingredient": "exact ingredient name", "status": "halal|haram|questionable", "reason": "max 10 words"}}
  ]
}}

If no ingredient list is visible:
{{"has_halal_logo": false, "halal_logo_name": null, "ingredients_text": "", "results": []}}"""

    try:
        response = client.chat.completions.create(
            model=settings.GROQ_VISION_MODEL,
            messages=[
                {
                    "role": "user",
                    "content": [
                        {
                            "type": "image_url",
                            "image_url": {
                                "url": f"data:{media_type};base64,{base64_image}"
                            },
                        },
                        {"type": "text", "text": prompt},
                    ],
                }
            ],
            max_tokens=4000,
        )
        raw = (response.choices[0].message.content or "").strip()

        try:
            return _extract_json_object(raw)
        except json.JSONDecodeError:
            repair = client.chat.completions.create(
                model=settings.GROQ_TEXT_MODEL,
                messages=[
                    {
                        "role": "user",
                        "content": f"Fix this broken JSON and return only valid JSON:\n{raw}",
                    }
                ],
                max_tokens=4000,
            )
            fixed = (repair.choices[0].message.content or "").strip()
            return _extract_json_object(fixed)
    except Exception as exc:
        raise ValueError(f"Image analysis failed: {exc}") from exc
