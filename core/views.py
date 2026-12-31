from django.shortcuts import get_object_or_404, render

from .models import AnalysisResult, Ingredient, Madhab


def index(request):
    recent = AnalysisResult.objects.order_by("-created_at")[:6]
    return render(
        request,
        "core/index.html",
        {
            "madhab_choices": Madhab.choices,
            "recent": recent,
            "ingredient_count": Ingredient.objects.count(),
        },
    )


def ingredients_page(request):
    return render(
        request,
        "core/ingredients.html",
        {"ingredient_count": Ingredient.objects.count()},
    )


def result_detail(request, pk):
    result = get_object_or_404(AnalysisResult, pk=pk)
    counts = {"halal": 0, "questionable": 0, "haram": 0}
    for item in result.ingredient_results or []:
        st = item.get("status")
        if st in counts:
            counts[st] += 1

    return render(
        request,
        "core/result.html",
        {
            "result": result,
            "counts": counts,
        },
    )
