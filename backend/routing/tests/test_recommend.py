from routing.domain.recommend import (
    RiskSummary,
    RouteCandidate,
    ScoredSegment,
    comparison_route,
    explain,
    rank,
    summarize,
)
from routing.domain.risk import RiskLevel


def candidate(route_id, duration_s=3600, no_travel=0, severe=0, high=0, avg=0.0):
    return RouteCandidate(
        route_id=route_id,
        label=f"Route {route_id}",
        duration_s=duration_s,
        risk=RiskSummary(no_travel, severe, high, avg, RiskLevel.LOW),
    )


def best_of(*candidates):
    return rank(candidates)[0].route_id


def test_summarize_weights_by_miles():
    summary = summarize(
        [
            ScoredSegment(RiskLevel.LOW, 30),
            ScoredSegment(RiskLevel.HIGH, 10),
            ScoredSegment(RiskLevel.SEVERE, 10),
        ]
    )
    assert summary.severe_miles == 10
    assert summary.high_miles == 10
    assert summary.avg_risk == round((0 * 30 + 2 * 10 + 3 * 10) / 50, 2)
    assert summary.max_level == RiskLevel.SEVERE


def test_no_travel_ranks_last():
    assert best_of(candidate("A", no_travel=5), candidate("B", severe=100, duration_s=99999)) == "B"


def test_fewest_severe_miles_wins_first():
    assert best_of(candidate("A", severe=20), candidate("B", severe=5, high=300, avg=3)) == "B"


def test_high_miles_break_severe_tie():
    assert best_of(candidate("A", severe=5, high=50), candidate("B", severe=5, high=10, avg=2)) == "B"


def test_average_risk_breaks_high_tie():
    assert best_of(candidate("A", avg=1.2), candidate("B", avg=0.4, duration_s=9999)) == "B"


def test_travel_time_breaks_full_tie():
    assert best_of(candidate("A", duration_s=5000), candidate("B", duration_s=4000)) == "B"


def test_explain_names_the_deciding_rule():
    best, other = candidate("A", severe=0), candidate("B", severe=40)
    assert "Severe" in explain(best, other)
    assert "Route B" in explain(best, other)
    assert "faster" in explain(candidate("A", duration_s=100), candidate("B", duration_s=700))
    assert explain(best, None) == "Only one route was available."


def test_explain_states_time_cost_against_fastest_route():
    safe_slow = candidate("B", duration_s=3600 + 25 * 60, severe=0, high=20)
    runner_up = candidate("C", duration_s=5 * 3600, severe=0, high=40)
    fast_risky = candidate("A", duration_s=3600, severe=10, high=80)
    ranked = rank([fast_risky, safe_slow, runner_up])
    assert ranked[0] is safe_slow

    other = comparison_route(safe_slow, ranked)
    assert other is fast_risky  # explained against the fastest route, not the runner-up
    text = explain(safe_slow, other)
    assert "Fewer Severe miles: 0 against 10 on Route A." in text
    assert "Costs 25 min more." in text


def test_comparison_route_is_runner_up_when_best_is_fastest():
    best = candidate("A", duration_s=1000)
    second = candidate("B", duration_s=2000, high=5)
    third = candidate("C", duration_s=1500, severe=5)
    ranked = rank([best, second, third])
    assert comparison_route(best, ranked) is second
    assert comparison_route(best, [best]) is None
