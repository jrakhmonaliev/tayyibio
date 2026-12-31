from rest_framework import serializers

from .models import AnalysisResult, Ingredient


class IngredientSerializer(serializers.ModelSerializer):
    class Meta:
        model = Ingredient
        fields = ["id", "name", "aliases", "status", "source", "source_url", "notes"]


class AnalysisResultSerializer(serializers.ModelSerializer):
    ingredients = serializers.JSONField(source="ingredient_results", read_only=True)

    class Meta:
        model = AnalysisResult
        fields = [
            "id",
            "product_name",
            "barcode",
            "madhab",
            "overall_status",
            "ingredients",
            "unknown_ingredients",
            "ai_used",
            "created_at",
        ]
