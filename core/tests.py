from io import BytesIO
from unittest.mock import patch

from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import TestCase
from PIL import Image
from rest_framework.test import APIClient

from .classifier import classify, parse_ingredients
from .models import AnalysisResult, Ingredient, Madhab, UserProfile


class ClassifierTests(TestCase):
    def setUp(self):
        call_command("seed_ingredients", verbosity=0)

    def test_parse_ingredients_preserves_sub_ingredients(self):
        tokens = parse_ingredients(
            "Ingredients: Sugar (50%), Dark Chocolate (Cocoa Mass, Soy Lecithin), E471"
        )
        self.assertIn("sugar", tokens)
        self.assertIn("cocoa mass", tokens)
        self.assertIn("soy lecithin", tokens)
        self.assertIn("e471", tokens)

    def test_madhab_ruling_differs_for_shellfish(self):
        hanafi = classify("Water, Salt, Shrimp", Madhab.HANAFI, use_ai=False)
        shafii = classify("Water, Salt, Shrimp", Madhab.SHAFII, use_ai=False)

        self.assertEqual(hanafi.overall_status, "haram")
        self.assertEqual(shafii.overall_status, "halal")

    def test_haram_overrides_questionable_and_halal(self):
        report = classify("Water, Sugar, E471, Pork Gelatin", Madhab.SHAFII, use_ai=False)
        self.assertEqual(report.overall_status, "haram")


class ApiAndWebTests(TestCase):
    def setUp(self):
        call_command("seed_ingredients", verbosity=0)
        self.client = APIClient()

    def test_health_and_ingredients_endpoints(self):
        res = self.client.get("/api/health/")
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.data["status"], "ok")
        self.assertGreater(res.data["ingredients_indexed"], 100)

        res = self.client.get("/api/ingredients/?q=e471")
        self.assertEqual(res.status_code, 200)
        self.assertGreaterEqual(res.data["count"], 1)

    def test_text_analysis_endpoint(self):
        res = self.client.post(
            "/api/analyze/text/",
            {
                "ingredients": "Water, Sugar, E471, Salt",
                "madhab": "hanafi",
                "product_name": "Sample Drink",
            },
            format="json",
        )
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.data["overall_status"], "questionable")
        self.assertEqual(len(res.data["ingredients"]), 4)
        self.assertEqual(res.data["summary"]["halal"], 3)
        self.assertEqual(res.data["summary"]["questionable"], 1)

    def test_text_analysis_rejects_invalid_madhab(self):
        res = self.client.post(
            "/api/analyze/text/",
            {"ingredients": "Water, Salt", "madhab": "invalid"},
            format="json",
        )
        self.assertEqual(res.status_code, 400)

    @patch("core.api_views.fetch_by_barcode")
    def test_barcode_analysis_endpoint(self, mock_fetch):
        mock_fetch.return_value = {
            "found": True,
            "product_name": "Demo Noodles",
            "ingredients_text": "Wheat Flour, Water, Salt, Shrimp",
            "brands": "DemoCo",
            "image_url": "",
            "source": "openfoodfacts",
        }

        res = self.client.post(
            "/api/analyze/barcode/",
            {"barcode": "1234567890123", "madhab": "hanafi"},
            format="json",
        )
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.data["overall_status"], "haram")
        self.assertEqual(res.data["product"]["name"], "Demo Noodles")

    @patch("core.ocr.extract_and_classify_from_image")
    def test_image_analysis_endpoint_with_halal_logo(self, mock_ocr):
        mock_ocr.return_value = {
            "has_halal_logo": True,
            "halal_logo_name": "JAKIM",
            "ingredients_text": "Water, Sugar, Gelatin",
            "results": [
                {"ingredient": "Water", "status": "halal", "reason": "Halal"},
                {"ingredient": "Gelatin", "status": "questionable", "reason": "Source"},
            ],
        }

        buf = BytesIO()
        Image.new("RGB", (50, 50), "white").save(buf, format="PNG")
        upload = SimpleUploadedFile("label.png", buf.getvalue(), content_type="image/png")

        res = self.client.post(
            "/api/analyze/image/",
            {"image": upload, "madhab": "hanafi"},
            format="multipart",
        )
        self.assertEqual(res.status_code, 200)
        self.assertTrue(res.data["has_halal_logo"])
        self.assertEqual(res.data["overall_status"], "halal")

    def test_auth_profile_scan_count_and_community_vote(self):
        reg = self.client.post(
            "/api/auth/register/",
            {
                "username": "tester",
                "email": "tester@example.com",
                "password": "password123",
                "madhab": "shafii",
            },
            format="json",
        )
        self.assertEqual(reg.status_code, 201)
        access = reg.data["access"]
        refresh = reg.data["refresh"]

        # Refresh token works
        ref = self.client.post(
            "/api/auth/token/refresh/", {"refresh": refresh}, format="json"
        )
        self.assertEqual(ref.status_code, 200)
        self.assertIn("access", ref.data)

        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {access}")

        # Analysis increments scan count
        self.client.post(
            "/api/analyze/text/",
            {"ingredients": "Water, Salt", "madhab": "shafii"},
            format="json",
        )
        prof = self.client.get("/api/auth/profile/")
        self.assertEqual(prof.status_code, 200)
        self.assertEqual(prof.data["total_scans"], 1)

        # Update profile
        upd = self.client.patch(
            "/api/auth/profile/update/",
            {"madhab": "maliki", "country": "us"},
            format="json",
        )
        self.assertEqual(upd.status_code, 200)
        self.assertEqual(upd.data["madhab"], "maliki")
        self.assertEqual(upd.data["country"], "US")

        # Community vote
        vote = self.client.post(
            "/api/community/report/",
            {"barcode": "737628064502", "vote": "confirmed_halal", "madhab": "maliki"},
            format="json",
        )
        self.assertEqual(vote.status_code, 200)
        self.assertEqual(vote.data["community_verdict"], "halal")

        score = self.client.get("/api/community/score/737628064502/")
        self.assertEqual(score.status_code, 200)
        self.assertEqual(score.data["total_votes"], 1)

    def test_web_pages_render(self):
        result = AnalysisResult.objects.create(
            raw_text="Water, Salt",
            product_name="Test Water",
            madhab="hanafi",
            overall_status="halal",
            ingredient_results=[
                {"original": "water", "matched_name": "water", "status": "halal", "source": "Halal"}
            ],
        )
        for path in ["/", "/ingredients/", "/login/", "/register/", "/profile/", f"/result/{result.id}/", "/api/docs/"]:
            resp = self.client.get(path)
            self.assertEqual(resp.status_code, 200, f"Failed on {path}")

    def test_admin_url_is_hidden_when_unset_in_prod(self):
        import importlib
        from django.test import override_settings
        from django.urls import clear_url_caches
        import tayyib_io.urls as project_urls

        with override_settings(DEBUG=False, ADMIN_URL=""):
            importlib.reload(project_urls)
            clear_url_caches()
            self.assertEqual(self.client.get("/admin/").status_code, 404)

        with override_settings(DEBUG=False, ADMIN_URL="secret-ops-9f2a"):
            importlib.reload(project_urls)
            clear_url_caches()
            self.assertEqual(self.client.get("/admin/").status_code, 404)
            self.assertIn(self.client.get("/secret-ops-9f2a/").status_code, (200, 302))

        importlib.reload(project_urls)
        clear_url_caches()
