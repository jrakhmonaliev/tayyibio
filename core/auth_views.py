from django.contrib.auth import authenticate
from django.contrib.auth.models import User
from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework_simplejwt.tokens import RefreshToken

from .models import Madhab, UserProfile

VALID_MADHABS = {m.value for m in Madhab}


def _tokens_for_user(user):
    refresh = RefreshToken.for_user(user)
    return {"refresh": str(refresh), "access": str(refresh.access_token)}


@api_view(["POST"])
@permission_classes([AllowAny])
def register(request):
    username = str(request.data.get("username", "")).strip()
    email = str(request.data.get("email", "")).strip().lower()
    password = str(request.data.get("password", "")).strip()
    madhab = str(request.data.get("madhab", Madhab.HANAFI)).strip().lower()
    country = str(request.data.get("country", "")).strip().upper()[:2]

    if not username or not email or not password:
        return Response(
            {"error": "username, email, and password are required."},
            status=status.HTTP_400_BAD_REQUEST,
        )
    if len(password) < 8:
        return Response(
            {"error": "Password must be at least 8 characters."},
            status=status.HTTP_400_BAD_REQUEST,
        )
    if madhab not in VALID_MADHABS:
        return Response(
            {"error": "madhab must be hanafi, maliki, shafii, or hanbali."},
            status=status.HTTP_400_BAD_REQUEST,
        )
    if User.objects.filter(username__iexact=username).exists():
        return Response(
            {"error": "Username is already taken."},
            status=status.HTTP_400_BAD_REQUEST,
        )
    if User.objects.filter(email__iexact=email).exists():
        return Response(
            {"error": "Email is already registered."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    user = User.objects.create_user(username=username, email=email, password=password)
    UserProfile.objects.create(user=user, madhab=madhab, country=country)

    return Response(
        {
            "user": {
                "id": user.id,
                "username": user.username,
                "email": user.email,
                "madhab": madhab,
                "country": country,
            },
            **_tokens_for_user(user),
        },
        status=status.HTTP_201_CREATED,
    )


@api_view(["POST"])
@permission_classes([AllowAny])
def login(request):
    username = str(request.data.get("username", "")).strip()
    password = str(request.data.get("password", "")).strip()

    if not username or not password:
        return Response(
            {"error": "username and password are required."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    user = authenticate(username=username, password=password)
    if not user:
        return Response(
            {"error": "Invalid username or password."},
            status=status.HTTP_401_UNAUTHORIZED,
        )

    prof, _ = UserProfile.objects.get_or_create(user=user)
    return Response(
        {
            "user": {
                "id": user.id,
                "username": user.username,
                "email": user.email,
                "madhab": prof.madhab,
                "country": prof.country,
            },
            **_tokens_for_user(user),
        }
    )


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def profile(request):
    user = request.user
    prof, _ = UserProfile.objects.get_or_create(user=user)
    return Response(
        {
            "id": user.id,
            "username": user.username,
            "email": user.email,
            "madhab": prof.madhab,
            "country": prof.country,
            "total_scans": prof.total_scans,
            "joined": user.date_joined,
        }
    )


@api_view(["PATCH"])
@permission_classes([IsAuthenticated])
def update_profile(request):
    prof, _ = UserProfile.objects.get_or_create(user=request.user)

    if "madhab" in request.data:
        madhab = str(request.data.get("madhab", "")).strip().lower()
        if madhab not in VALID_MADHABS:
            return Response(
                {"error": "madhab must be hanafi, maliki, shafii, or hanbali."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        prof.madhab = madhab

    if "country" in request.data:
        prof.country = str(request.data.get("country", "")).strip().upper()[:2]

    prof.save()
    return Response({"madhab": prof.madhab, "country": prof.country})
