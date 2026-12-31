from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response

from .models import Madhab, ProductCommunityReport, ProductCommunityScore, VoteChoice

VALID_VOTES = {v.value for v in VoteChoice}
VALID_MADHABS = {m.value for m in Madhab}


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def submit_report(request):
    barcode = str(request.data.get("barcode", "")).strip()
    vote = str(request.data.get("vote", "")).strip()
    product_name = str(request.data.get("product_name", "")).strip()[:255]
    note = str(request.data.get("note", "")).strip()
    madhab = str(request.data.get("madhab", Madhab.HANAFI)).strip().lower()
    country = str(request.data.get("country", "")).strip().upper()[:2]

    if not barcode:
        return Response(
            {"error": "barcode is required."}, status=status.HTTP_400_BAD_REQUEST
        )
    if vote not in VALID_VOTES:
        return Response(
            {"error": f"vote must be one of {sorted(VALID_VOTES)}."},
            status=status.HTTP_400_BAD_REQUEST,
        )
    if madhab not in VALID_MADHABS:
        madhab = Madhab.HANAFI

    _, created = ProductCommunityReport.objects.update_or_create(
        user=request.user,
        barcode=barcode,
        defaults={
            "vote": vote,
            "product_name": product_name,
            "note": note,
            "madhab": madhab,
            "country": country,
        },
    )

    score = _update_score(barcode, product_name)
    return Response(
        {
            "message": "Vote saved.",
            "vote": vote,
            "created": created,
            "community_verdict": score.community_verdict,
            "total_votes": score.total_votes,
        },
        status=status.HTTP_200_OK,
    )


@api_view(["GET"])
@permission_classes([AllowAny])
def get_score(request, barcode):
    score = ProductCommunityScore.objects.filter(barcode=barcode).first()
    if not score:
        return Response(
            {
                "barcode": barcode,
                "community_verdict": "unverified",
                "total_votes": 0,
                "confirmed_halal_count": 0,
                "found_issue_count": 0,
                "not_sure_count": 0,
            }
        )

    return Response(
        {
            "barcode": score.barcode,
            "product_name": score.product_name,
            "community_verdict": score.community_verdict,
            "total_votes": score.total_votes,
            "confirmed_halal_count": score.confirmed_halal_count,
            "found_issue_count": score.found_issue_count,
            "not_sure_count": score.not_sure_count,
            "last_updated": score.last_updated,
        }
    )


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def my_vote(request, barcode):
    report = ProductCommunityReport.objects.filter(
        user=request.user, barcode=barcode
    ).first()
    if not report:
        return Response({"vote": None, "note": ""})
    return Response({"vote": report.vote, "note": report.note})


def _update_score(barcode, product_name=""):
    reports = ProductCommunityReport.objects.filter(barcode=barcode)
    score, _ = ProductCommunityScore.objects.get_or_create(barcode=barcode)

    if product_name:
        score.product_name = product_name
    score.confirmed_halal_count = reports.filter(
        vote=VoteChoice.CONFIRMED_HALAL
    ).count()
    score.found_issue_count = reports.filter(vote=VoteChoice.FOUND_ISSUE).count()
    score.not_sure_count = reports.filter(vote=VoteChoice.NOT_SURE).count()
    score.recalculate()
    return score
