import logging

import requests

logger = logging.getLogger(__name__)

OFF_WORLD_API = "https://world.openfoodfacts.org/api/v0/product/{barcode}.json"
OFF_COUNTRY_API = "https://{cc}.openfoodfacts.org/api/v0/product/{barcode}.json"


def fetch_by_barcode(barcode: str, country_code: str = "") -> dict:
    barcode = barcode.strip()
    country_code = country_code.strip().upper()[:2]

    cached = _check_cache(barcode, country_code)
    if cached:
        return {**cached, "source": "cache"}

    off_result = _fetch_open_food_facts(barcode, country_code)
    if off_result["found"] and off_result.get("ingredients_text", "").strip():
        _save_to_cache(barcode, country_code, off_result, source="openfoodfacts")
        return {**off_result, "source": "openfoodfacts"}

    if off_result["found"]:
        return {
            **off_result,
            "source": "openfoodfacts",
        }

    return {
        "found": False,
        "error": "Product not found in Open Food Facts.",
        "fallback": "upload_label",
    }


def _check_cache(barcode: str, country_code: str):
    from .models import CountryProduct

    try:
        candidates = [country_code, ""] if country_code else [""]
        for cc in candidates:
            cp = CountryProduct.objects.filter(barcode=barcode, country_code=cc).first()
            if cp and cp.ingredients_text:
                return {
                    "found": True,
                    "product_name": cp.product_name,
                    "ingredients_text": cp.ingredients_text,
                    "image_url": cp.image_url,
                    "brands": cp.brand,
                }
    except Exception as exc:
        logger.warning("Barcode cache lookup failed: %s", exc)
    return None


def _fetch_open_food_facts(barcode: str, country_code: str) -> dict:
    urls = []
    if country_code:
        urls.append(OFF_COUNTRY_API.format(cc=country_code.lower(), barcode=barcode))
    urls.append(OFF_WORLD_API.format(barcode=barcode))

    for url in urls:
        result = _call_off(url)
        if result["found"]:
            return result

    return {"found": False, "error": "Not in Open Food Facts."}


def _call_off(url: str) -> dict:
    try:
        resp = requests.get(
            url, timeout=8, headers={"User-Agent": "TayyibIO/1.0 (+https://tayyib.io)"}
        )
        resp.raise_for_status()
        data = resp.json()
    except Exception as exc:
        return {"found": False, "error": str(exc)}

    if data.get("status") != 1:
        return {"found": False, "error": "Product not found."}

    product = data.get("product", {})
    ingredients = (
        product.get("ingredients_text_en")
        or product.get("ingredients_text")
        or ""
    ).strip()

    return {
        "found": True,
        "product_name": product.get("product_name", ""),
        "ingredients_text": ingredients,
        "image_url": product.get("image_front_url") or product.get("image_url", ""),
        "brands": product.get("brands", ""),
    }


def _save_to_cache(
    barcode: str,
    country_code: str,
    result: dict,
    source: str,
    low_confidence: bool = False,
):
    from .models import CountryProduct

    try:
        CountryProduct.objects.update_or_create(
            barcode=barcode,
            country_code=country_code,
            defaults={
                "product_name": result.get("product_name", ""),
                "ingredients_text": result.get("ingredients_text", ""),
                "image_url": result.get("image_url", ""),
                "brand": result.get("brands") or result.get("brand", ""),
                "source": source,
                "low_confidence": low_confidence,
            },
        )
    except Exception as exc:
        logger.error("Failed to cache barcode %s: %s", barcode, exc)
