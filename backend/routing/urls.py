from django.urls import path

from .views import PlaceSuggestView, PlanTripView

urlpatterns = [
    path("routes/plan", PlanTripView.as_view(), name="plan-trip"),
    path("places/suggest", PlaceSuggestView.as_view(), name="place-suggest"),
]
