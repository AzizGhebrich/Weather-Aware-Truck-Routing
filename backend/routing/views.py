import logging

from rest_framework import status
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from .planner import InvalidTrip, TripRequest, plan_trip
from .serializers import TripRequestSerializer
from .services.directions import NoRouteFound
from .services.geocoding import LocationNotFound
from .services.http import ExternalServiceError
from .services.places import suggest_places

logger = logging.getLogger(__name__)


SERVICE_NAMES = {"weather": "weather service (Open-Meteo)"}


def rate_limit_message(exc: ExternalServiceError) -> str:
    """Say which limit was hit and how long to wait, from the service's own answer.

    Open-Meteo's free tier has per-minute, per-hour and per-day limits; only the
    first is fixed by waiting a minute.
    """
    name = SERVICE_NAMES.get(exc.service, f"{exc.service} service")
    reason = exc.reason.lower()
    wait = _wait_text(exc.retry_after)
    if "daily" in reason:
        when = f"in about {wait}" if wait else "tomorrow"
        return f"The free {name} has used up its daily request limit. Planning will work again {when}."
    if "hourly" in reason:
        when = f"in about {wait}" if wait else "within the hour"
        return f"The free {name} has used up its hourly request limit. Planning will work again {when}."
    return f"The free {name} rate limit was reached. Please wait {wait or 'a minute'} and retry."


def _wait_text(seconds: float | None) -> str | None:
    if seconds is None:
        return None
    minutes = max(1, round(seconds / 60))
    if minutes < 90:
        return "1 minute" if minutes == 1 else f"{minutes} minutes"
    hours, rest = divmod(minutes, 60)
    return f"{hours} h {rest:02d} min"


def _point(value: dict | None) -> tuple[float, float] | None:
    return (value["lat"], value["lon"]) if value else None


class PlanTripView(APIView):
    """POST /api/routes/plan: three routes with checkpoint risk, a recommendation and heatmap data."""

    def post(self, request: Request) -> Response:
        serializer = TripRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        trip = TripRequest(
            origin=data["origin"],
            destination=data["destination"],
            departure=data["departure"],
            load_lb=data["load_lb"],
            interval_miles=int(data["interval_miles"]),
            origin_point=_point(data.get("origin_point")),
            destination_point=_point(data.get("destination_point")),
        )
        try:
            return Response(plan_trip(trip))
        except LocationNotFound as exc:
            return Response(
                {
                    "detail": f"Location not found: {exc.query}. Check the spelling, "
                    "or add the state (for example: Columbus, OH)."
                },
                status=status.HTTP_400_BAD_REQUEST,
            )
        except NoRouteFound:
            return Response(
                {"detail": "No road route connects these places. Check the origin and destination."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        except InvalidTrip as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        except ExternalServiceError as exc:
            if exc.rate_limited:
                logger.warning("Rate limited by %s: %s", exc.service, exc.reason or exc)
                return Response({"detail": rate_limit_message(exc)}, status=status.HTTP_503_SERVICE_UNAVAILABLE)
            logger.exception("External service failed")
            return Response(
                {"detail": f"The {exc.service} service is unavailable. Please try again."},
                status=status.HTTP_502_BAD_GATEWAY,
            )


class PlaceSuggestView(APIView):
    """GET /api/places/suggest?q=colum: up to six matching cities, counties or states (Photon)."""

    def get(self, request: Request) -> Response:
        query = request.query_params.get("q", "")[:100]
        try:
            results = suggest_places(query)
        except ExternalServiceError:
            # Suggestions are a convenience: the user can still type a place and plan.
            logger.warning("Place suggestions unavailable", exc_info=True)
            return Response({"results": [], "available": False})
        return Response({"results": [s.as_dict() for s in results], "available": True})
