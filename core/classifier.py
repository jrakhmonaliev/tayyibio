import re
from dataclasses import dataclass, field
from typing import Optional

from .models import Ingredient, IngredientStatus

STATUS_PRIORITY = {
    IngredientStatus.HARAM: 4,
    IngredientStatus.HANAFI_HARAM: 3,
    IngredientStatus.SHAFII_HARAM: 3,
    IngredientStatus.MALIKI_HARAM: 3,
    IngredientStatus.HANBALI_HARAM: 3,
    IngredientStatus.QUESTIONABLE: 2,
    IngredientStatus.HALAL: 1,
}

MADHAB_HARAM_STATUSES = {
    IngredientStatus.HANAFI_HARAM,
    IngredientStatus.SHAFII_HARAM,
    IngredientStatus.MALIKI_HARAM,
    IngredientStatus.HANBALI_HARAM,
}

VALID_VERDICTS = {
    IngredientStatus.HALAL,
    IngredientStatus.HARAM,
    IngredientStatus.QUESTIONABLE,
}

PREFIX_RE = re.compile(
    r"^(?:ingredients?|contains?|may contain(?:\s+traces\s+of)?|allergens?)\s*:\s*",
    re.IGNORECASE,
)
PERCENT_RE = re.compile(r"\b\d+(?:[.,]\d+)?\s*%")


@dataclass
class IngredientResult:
    original: str
    matched_name: Optional[str]
    status: str
    source: str
    source_url: str
    notes: str
    ai_classified: bool = False


@dataclass
class ClassificationReport:
    overall_status: str
    ingredient_results: list[IngredientResult] = field(default_factory=list)
    unknown_ingredients: list[str] = field(default_factory=list)
    ai_used: bool = False


def parse_ingredients(raw_text: str) -> list[str]:
    text = PREFIX_RE.sub("", raw_text.strip()).lower()
    text = PERCENT_RE.sub("", text)
    # Turn parentheses/brackets into separators so sub-ingredients aren't dropped
    text = re.sub(r"[\(\)\[\]\{\}]", ",", text)
    raw_tokens = re.split(r"[,;•\n\|]+", text)

    cleaned = []
    seen = set()
    for token in raw_tokens:
        token = re.sub(r"\s+", " ", token).strip(" *.-_:")
        if len(token) < 2 or token in seen:
            continue
        seen.add(token)
        cleaned.append(token)
    return cleaned


def _build_ingredient_index() -> dict[str, Ingredient]:
    index: dict[str, Ingredient] = {}
    for ingredient in Ingredient.objects.all():
        index[ingredient.name.lower()] = ingredient
        for alias in ingredient.aliases or []:
            index[alias.lower()] = ingredient
    return index


def lookup_ingredient(
    token: str, index: Optional[dict[str, Ingredient]] = None
) -> Optional[Ingredient]:
    key = token.lower()
    if index is not None:
        return index.get(key)

    match = Ingredient.objects.filter(name__iexact=key).first()
    if match:
        return match
    return _build_ingredient_index().get(key)


def classify(raw_text: str, madhab: str, use_ai: bool = True) -> ClassificationReport:
    from .ai_fallback import classify_unknown_ingredients

    tokens = parse_ingredients(raw_text)
    index = _build_ingredient_index()
    results: list[IngredientResult] = []
    unknowns: list[str] = []

    for token in tokens:
        ingredient = lookup_ingredient(token, index=index)
        if ingredient:
            results.append(
                IngredientResult(
                    original=token,
                    matched_name=ingredient.name,
                    status=ingredient.get_status_for_madhab(madhab),
                    source=ingredient.source,
                    source_url=ingredient.source_url,
                    notes=ingredient.notes,
                )
            )
        else:
            unknowns.append(token)

    ai_used = False
    remaining_unknowns: list[str] = []
    if unknowns and use_ai:
        ai_results = classify_unknown_ingredients(unknowns, madhab)
        if ai_results:
            ai_used = True
            for item in ai_results:
                verdict = item.get("status", IngredientStatus.QUESTIONABLE).lower()
                if verdict not in VALID_VERDICTS:
                    verdict = IngredientStatus.QUESTIONABLE
                results.append(
                    IngredientResult(
                        original=item.get("ingredient", ""),
                        matched_name=item.get("ingredient", ""),
                        status=verdict,
                        source=item.get("reason", ""),
                        source_url="",
                        notes="Classified by AI — verify independently.",
                        ai_classified=True,
                    )
                )
        else:
            remaining_unknowns = unknowns
    elif unknowns:
        remaining_unknowns = unknowns

    if not results:
        overall = IngredientStatus.QUESTIONABLE
    else:
        overall = max(results, key=lambda r: STATUS_PRIORITY.get(r.status, 0)).status
        if overall in MADHAB_HARAM_STATUSES:
            overall = IngredientStatus.HARAM

    return ClassificationReport(
        overall_status=overall,
        ingredient_results=results,
        unknown_ingredients=remaining_unknowns,
        ai_used=ai_used,
    )
