from django.db.models import F, Q
from rest_framework import status
from rest_framework.decorators import api_view, parser_classes
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.response import Response

from .barcode import fetch_by_barcode
from .classifier import (
    STATUS_PRIORITY,
    VALID_VERDICTS,
    ClassificationReport,
    IngredientResult,
    IngredientStatus,
    classify,
)
from .models import (
    AnalysisResult,
    Ingredient,
    Madhab,
    ProductCommunityScore,
    UserProfile,
)
from .serializers import AnalysisResultSerializer, IngredientSerializer

VALID_MADHABS = {m.value for m in Madhab}
MAX_IMAGE_BYTES = 10 * 1024 * 1024
ALLOWED_IMAGE_TYPES = {"image/jpeg", "image/png", "image/webp"}


def _validate_madhab(raw_madhab):
    madhab = (raw_madhab or Madhab.HANAFI).strip().lower()
    if madhab not in VALID_MADHABS:
        return None
    return madhab


def _increment_user_scans(request):
    if request.user and request.user.is_authenticated:
        profile, _ = UserProfile.objects.get_or_create(user=request.user)
        UserProfile.objects.filter(pk=profile.pk).update(
            total_scans=F("total_scans") + 1
        )


def _save_result(raw_text, madhab, report, product_name="", barcode=""):
    return AnalysisResult.objects.create(
        raw_text=raw_text,
        barcode=barcode,
        product_name=product_name,
        madhab=madhab,
        overall_status=report.overall_status,
        ingredient_results=[
            {
                "original": r.original,
                "matched_name": r.matched_name,
                "status": r.status,
                "source": r.source,
                "source_url": r.source_url,
                "notes": r.notes,
                "ai_classified": r.ai_classified,
            }
            for r in report.ingredient_results
        ],
        unknown_ingredients=report.unknown_ingredients,
        ai_used=report.ai_used,
    )


def _build_response(result, report):
    counts = {"halal": 0, "questionable": 0, "haram": 0}
    for r in report.ingredient_results:
        if r.status in counts:
            counts[r.status] += 1

    return {
        "id": result.id,
        "overall_status": report.overall_status,
        "madhab": result.madhab,
        "product_name": result.product_name,
        "barcode": result.barcode,
        "ai_used": report.ai_used,
        "summary": counts,
        "ingredients": [
            {
                "original": r.original,
                "matched_name": r.matched_name,
                "status": r.status,
                "source": r.source,
                "source_url": r.source_url,
                "notes": r.notes,
                "ai_classified": r.ai_classified,
            }
            for r in report.ingredient_results
        ],
        "unknown_ingredients": report.unknown_ingredients,
        "created_at": result.created_at,
    }


@api_view(["GET"])
def api_health(request):
    return Response(
        {
            "status": "ok",
            "ingredients_indexed": Ingredient.objects.count(),
        }
    )


@api_view(["GET"])
def api_ingredients(request):
    query = request.query_params.get("q", "").strip()
    status_filter = request.query_params.get("status", "").strip().lower()

    qs = Ingredient.objects.all()
    if status_filter and status_filter != "all":
        if status_filter == "madhab":
            qs = qs.filter(
                status__in=[
                    IngredientStatus.HANAFI_HARAM,
                    IngredientStatus.MALIKI_HARAM,
                    IngredientStatus.SHAFII_HARAM,
                    IngredientStatus.HANBALI_HARAM,
                ]
            )
        else:
            qs = qs.filter(status=status_filter)

    if query:
        q_lower = query.lower()
        qs = [
            ing
            for ing in qs
            if q_lower in ing.name.lower()
            or q_lower in ing.source.lower()
            or any(q_lower in alias.lower() for alias in (ing.aliases or []))
        ]

    serializer = IngredientSerializer(qs, many=True)
    return Response({"count": len(serializer.data), "results": serializer.data})


@api_view(["POST"])
def api_analyze_text(request):
    raw_text = str(request.data.get("ingredients", "")).strip()
    madhab = _validate_madhab(request.data.get("madhab"))
    product_name = str(request.data.get("product_name", "")).strip()[:255]

    if not raw_text:
        return Response(
            {"error": "ingredients field is required."},
            status=status.HTTP_400_BAD_REQUEST,
        )
    if not madhab:
        return Response(
            {"error": "madhab must be hanafi, maliki, shafii, or hanbali."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    report = classify(raw_text, madhab)
    result = _save_result(raw_text, madhab, report, product_name=product_name)
    _increment_user_scans(request)

    return Response(_build_response(result, report), status=status.HTTP_200_OK)


@api_view(["POST"])
def api_analyze_barcode(request):
    barcode = str(request.data.get("barcode", "")).strip()
    madhab = _validate_madhab(request.data.get("madhab"))
    country_code = str(request.data.get("country_code", "")).strip().upper()[:2]

    if not barcode:
        return Response(
            {"error": "barcode field is required."},
            status=status.HTTP_400_BAD_REQUEST,
        )
    if not madhab:
        return Response(
            {"error": "madhab must be hanafi, maliki, shafii, or hanbali."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    if not country_code and request.user and request.user.is_authenticated:
        profile = UserProfile.objects.filter(user=request.user).first()
        if profile and profile.country:
            country_code = profile.country[:2]

    product = fetch_by_barcode(barcode, country_code=country_code)

    if not product["found"]:
        return Response(
            {
                "error": product.get("error", "Product not found."),
                "fallback": product.get("fallback", "upload_label"),
            },
            status=status.HTTP_404_NOT_FOUND,
        )

    ingredients_text = product.get("ingredients_text", "").strip()
    if not ingredients_text:
        return Response(
            {
                "error": f"'{product.get('product_name') or barcode}' was found, but Open Food Facts has no ingredient list for it.",
                "fallback": "upload_label",
            },
            status=status.HTTP_422_UNPROCESSABLE_ENTITY,
        )

    report = classify(ingredients_text, madhab)
    result = _save_result(
        ingredients_text,
        madhab,
        report,
        product_name=product.get("product_name", ""),
        barcode=barcode,
    )
    _increment_user_scans(request)

    score = ProductCommunityScore.objects.filter(barcode=barcode).first()
    community = (
        {
            "verdict": score.community_verdict,
            "total_votes": score.total_votes,
            "confirmed_halal_count": score.confirmed_halal_count,
            "found_issue_count": score.found_issue_count,
            "not_sure_count": score.not_sure_count,
        }
        if score
        else {"verdict": "unverified", "total_votes": 0}
    )

    return Response(
        {
            **_build_response(result, report),
            "product": {
                "name": product.get("product_name", ""),
                "brands": product.get("brands", ""),
                "image_url": product.get("image_url", ""),
                "barcode": barcode,
                "source": product.get("source", "openfoodfacts"),
            },
            "community": community,
        },
        status=status.HTTP_200_OK,
    )


@api_view(["POST"])
@parser_classes([MultiPartParser, FormParser])
def api_analyze_image(request):
    madhab = _validate_madhab(request.data.get("madhab"))
    image = request.FILES.get("image")

    if not madhab:
        return Response(
            {"error": "madhab must be hanafi, maliki, shafii, or hanbali."},
            status=status.HTTP_400_BAD_REQUEST,
        )
    if not image:
        return Response(
            {"error": "image file is required."},
            status=status.HTTP_400_BAD_REQUEST,
        )
    if image.size > MAX_IMAGE_BYTES:
        return Response(
            {"error": "Image exceeds the 10MB size limit."},
            status=status.HTTP_400_BAD_REQUEST,
        )
    if image.content_type and image.content_type not in ALLOWED_IMAGE_TYPES:
        return Response(
            {"error": "Only JPG, PNG, and WebP images are supported."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    try:
        from .ocr import extract_and_classify_from_image

        data = extract_and_classify_from_image(image, madhab)
    except ValueError as exc:
        return Response({"error": str(exc)}, status=status.HTTP_502_BAD_GATEWAY)

    ingredients_text = str(data.get("ingredients_text", "")).strip()
    has_halal_logo = bool(data.get("has_halal_logo", False))
    halal_logo_name = data.get("halal_logo_name") or None

    if not ingredients_text and not has_halal_logo:
        return Response(
            {"error": "Could not read an ingredient list from the photo. Try a sharper image."},
            status=status.HTTP_422_UNPROCESSABLE_ENTITY,
        )

    results = []
    for item in data.get("results", []):
        name = str(item.get("ingredient", "")).strip()
        if not name:
            continue
        if has_halal_logo:
            results.append(
                IngredientResult(
                    original=name,
                    matched_name=name,
                    status=IngredientStatus.HALAL,
                    source=f"Certified halal ({halal_logo_name or 'logo detected'}).",
                    source_url="",
                    notes="Extracted via vision model.",
                    ai_classified=True,
                )
            )
        else:
            verdict = str(item.get("status", "questionable")).lower()
            if verdict not in VALID_VERDICTS:
                verdict = IngredientStatus.QUESTIONABLE
            results.append(
                IngredientResult(
                    original=name,
                    matched_name=name,
                    status=verdict,
                    source=str(item.get("reason", "")),
                    source_url="",
                    notes="Extracted via vision model — verify independently.",
                    ai_classified=True,
                )
            )

    if has_halal_logo:
        overall = IngredientStatus.HALAL
    elif results:
        overall = max(results, key=lambda r: STATUS_PRIORITY.get(r.status, 0)).status
    else:
        overall = IngredientStatus.QUESTIONABLE

    report = ClassificationReport(
        overall_status=overall, ingredient_results=results, ai_used=True
    )
    result = _save_result(
        ingredients_text or "Halal logo detected",
        madhab,
        report,
        product_name=str(request.data.get("product_name", "")).strip()[:255],
    )
    _increment_user_scans(request)

    return Response(
        {
            **_build_response(result, report),
            "has_halal_logo": has_halal_logo,
            "halal_logo_name": halal_logo_name,
            "extracted_text": ingredients_text,
        },
        status=status.HTTP_200_OK,
    )


@api_view(["GET"])
def api_results(request):
    results = AnalysisResult.objects.order_by("-created_at")[:20]
    serializer = AnalysisResultSerializer(results, many=True)
    return Response(serializer.data)


@api_view(["GET"])
def api_result_detail(request, pk):
    result = AnalysisResult.objects.filter(pk=pk).first()
    if not result:
        return Response({"error": "Not found."}, status=status.HTTP_404_NOT_FOUND)
    return Response(AnalysisResultSerializer(result).data)
