"""Summarise each route's risk and pick the recommended one."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from .risk import RiskLevel


@dataclass(frozen=True)
class ScoredSegment:
    level: RiskLevel
    miles: float


@dataclass(frozen=True)
class RiskSummary:
    no_travel_miles: float
    severe_miles: float
    high_miles: float
    avg_risk: float  # mile-weighted mean level, 0 (Low) .. 4 (No Travel)
    max_level: RiskLevel


@dataclass(frozen=True)
class RouteCandidate:
    route_id: str
    label: str
    duration_s: float
    risk: RiskSummary


def summarize(segments: Sequence[ScoredSegment]) -> RiskSummary:
    total = sum(s.miles for s in segments)

    def miles_at(level: RiskLevel) -> float:
        return round(sum(s.miles for s in segments if s.level == level), 1)

    avg = sum(s.level * s.miles for s in segments) / total if total else 0.0
    return RiskSummary(
        no_travel_miles=miles_at(RiskLevel.NO_TRAVEL),
        severe_miles=miles_at(RiskLevel.SEVERE),
        high_miles=miles_at(RiskLevel.HIGH),
        avg_risk=round(avg, 2),
        max_level=max((s.level for s in segments), default=RiskLevel.LOW),
    )


def rank_key(c: RouteCandidate) -> tuple[float, float, float, float, float]:
    """Brief's order: fewest Severe miles, fewest High miles, lowest average
    risk, shortest time. No Travel miles come first (our assumption: a route the
    rules forbid should never be recommended over one they allow)."""
    r = c.risk
    return (r.no_travel_miles, r.severe_miles, r.high_miles, r.avg_risk, c.duration_s)


def rank(candidates: Sequence[RouteCandidate]) -> list[RouteCandidate]:
    return sorted(candidates, key=rank_key)


def comparison_route(best: RouteCandidate, ranked: Sequence[RouteCandidate]) -> RouteCandidate | None:
    """The route to explain the choice against: the fastest route when the
    recommendation is slower (that is the trade-off a driver weighs), otherwise
    the runner-up."""
    others = [c for c in ranked if c.route_id != best.route_id]
    if not others:
        return None
    fastest = min(others, key=lambda c: c.duration_s)
    return fastest if fastest.duration_s < best.duration_s else others[0]


def explain(best: RouteCandidate, other: RouteCandidate | None) -> str:
    """One or two sentences on why `best` was chosen over `other`."""
    if other is None:
        return "Only one route was available."
    b, o, name = best.risk, other.risk, other.label
    if b.no_travel_miles != o.no_travel_miles:
        why = f"Fewer No Travel miles: {b.no_travel_miles:.0f} against {o.no_travel_miles:.0f} on {name}."
    elif b.severe_miles != o.severe_miles:
        why = f"Fewer Severe miles: {b.severe_miles:.0f} against {o.severe_miles:.0f} on {name}."
    elif b.high_miles != o.high_miles:
        why = f"Same Severe miles, fewer High miles: {b.high_miles:.0f} against {o.high_miles:.0f} on {name}."
    elif b.avg_risk != o.avg_risk:
        why = f"Same Severe/High miles, lower average risk: {b.avg_risk:.2f} against {o.avg_risk:.2f} on {name}."
    else:
        saved_min = (other.duration_s - best.duration_s) / 60
        return f"Same weather risk as {name} and {saved_min:.0f} min faster."

    delta_min = round((best.duration_s - other.duration_s) / 60)
    if delta_min > 0:
        return f"{why} Costs {delta_min} min more."
    if delta_min < 0:
        return f"{why} Also {-delta_min} min faster."
    return why
