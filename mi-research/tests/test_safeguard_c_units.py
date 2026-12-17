"""Regression tests for Safeguard C units.

Safeguard C (mi/safeguards.py) compares ``resource_rents_pct_gdp`` — which is in
PERCENT of GDP everywhere in this repository (38.83 means 38.83%) — against
``SAFEGUARD_THRESHOLDS['C_reversal_risk']['resource_rents_trigger']``, now 30.0
percent. Rents strictly above 30.0 percent are a severity factor reported with
one decimal ("resource rents 38.8% > 30%"). ``youth_unemployment`` stays a
fraction (0.4 -> "youth unemployment 40.0% > 25%").
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from mi.constants import SAFEGUARD_THRESHOLDS  # noqa: E402
from mi.safeguards import (  # noqa: E402
    evaluate_all_safeguards,
    evaluate_safeguard_c,
    evaluate_safeguard_e,
)

RENT_FACTOR = "resource rents 38.8% > 30%"


def _transition(**extra):
    context = {"is_democratic_transition": True}
    context.update(extra)
    return evaluate_safeguard_c({"P1": 0.5}, context)


def test_threshold_is_percent_units():
    assert SAFEGUARD_THRESHOLDS["C_reversal_risk"]["resource_rents_trigger"] == 30.0


def test_low_rents_are_not_a_factor():
    result = _transition(resource_rents_pct_gdp=5.0)
    assert result["factors"] == []
    assert result["severity"] == "AT RISK"
    assert result["triggered"] is True


def test_high_rents_are_reported_as_percent():
    result = _transition(resource_rents_pct_gdp=38.83)
    assert result["factors"] == [RENT_FACTOR]
    assert result["severity"] == "PROBABLE reversal"


def test_boundary_values_do_not_guess_units():
    # 0.31 means 0.31 percent (not 31%) and is not a factor.
    for value in (0.31, 29.9, 30.0):
        result = _transition(resource_rents_pct_gdp=value)
        assert result["factors"] == [], value
        assert result["severity"] == "AT RISK", value
    # Four tenths of a percent above the trigger is a factor.
    result = _transition(resource_rents_pct_gdp=30.4)
    assert result["factors"] == ["resource rents 30.4% > 30%"]


def test_missing_or_none_rents_count_as_zero():
    # Key absent entirely, and key present but None, both count as 0.
    assert _transition()["factors"] == []
    assert _transition(resource_rents_pct_gdp=None)["factors"] == []
    # Other severity factors still work when rents are absent.
    assert _transition(growth_trajectory="declining")["factors"] == [
        "growth trajectory: declining"
    ]
    assert _transition(
        resource_rents_pct_gdp=None, growth_trajectory="declining"
    )["factors"] == ["growth trajectory: declining"]


def test_youth_unemployment_stays_a_fraction():
    result = _transition(youth_unemployment=0.4)
    assert result["factors"] == ["youth unemployment 40.0% > 25%"]
    # A compounding factor alone does not make the reversal "probable".
    assert result["severity"] == (
        "AT RISK (compounded by: youth unemployment 40.0% > 25%)"
    )
    # 0.25 exactly is not above the trigger.
    assert _transition(youth_unemployment=0.25)["factors"] == []


def test_transitions_are_always_flagged():
    not_transition = evaluate_safeguard_c({"P1": 0.5}, {})
    assert not_transition["triggered"] is False
    for extra in ({}, {"resource_rents_pct_gdp": 38.83}):
        result = _transition(**extra)
        assert result["triggered"] is True


def test_evaluate_all_safeguards_matches_direct_call():
    country_score = {"pillar_scores": {"P1": 0.5}}
    context = {
        "is_democratic_transition": True,
        "resource_rents_pct_gdp": 38.83,
        "youth_unemployment": 0.4,
    }
    all_results = evaluate_all_safeguards(country_score, context)
    assert all_results["C"] == evaluate_safeguard_c(country_score["pillar_scores"], context)
    assert all_results["C"]["factors"] == [RENT_FACTOR, "youth unemployment 40.0% > 25%"]

    low = evaluate_all_safeguards(
        country_score,
        {"is_democratic_transition": True, "resource_rents_pct_gdp": 0.31},
    )
    assert low["C"]["factors"] == []
    assert low["C"]["severity"] == "AT RISK"


def test_strict_comparison_precedes_display_rounding():
    # The nearest representable floats on either side of 30 both display as 30.0,
    # but only the one actually above the threshold is a severity factor.
    below = _transition(resource_rents_pct_gdp=29.999999999999996)
    above = _transition(resource_rents_pct_gdp=30.000000000000004)
    assert below["factors"] == []
    assert below["severity"] == "AT RISK"
    assert above["factors"] == ["resource rents 30.0% > 30%"]
    assert above["severity"] == "PROBABLE reversal"


def test_aggregate_boundary_and_compounding_match_direct_result():
    pillars = {"P1": 0.5}
    for rents in (None, 0.31, 29.9, 30.0, 30.4):
        context = {
            "is_democratic_transition": True,
            "resource_rents_pct_gdp": rents,
            "youth_unemployment": 0.4,
        }
        direct = evaluate_safeguard_c(pillars, context)
        aggregate = evaluate_all_safeguards({"pillar_scores": pillars}, context)["C"]
        assert aggregate == direct
        expected_factors = ["youth unemployment 40.0% > 25%"]
        if rents == 30.4:
            expected_factors.insert(0, "resource rents 30.4% > 30%")
        assert direct["factors"] == expected_factors
        assert direct["triggered"] is True
        assert direct["severity"].startswith("PROBABLE reversal" if rents == 30.4 else "AT RISK")


def test_other_severity_factors_remain_effective_without_rents():
    for extra, factor in (
        ({"growth_trajectory": "stagnant"}, "growth trajectory: stagnant"),
        ({"growth_trajectory": "declining"}, "growth trajectory: declining"),
        ({"oda_dependent": True}, "ODA dependent"),
    ):
        for rents in (None, 5.0, 30.0):
            result = _transition(resource_rents_pct_gdp=rents, **extra)
            assert result["triggered"] is True
            assert result["severity"] == "PROBABLE reversal"
            assert result["factors"] == [factor]


def test_non_transition_does_not_evaluate_rents():
    result = evaluate_safeguard_c(
        {"P1": 0.5}, {"is_democratic_transition": False, "resource_rents_pct_gdp": "invalid"}
    )
    assert result["triggered"] is False
    assert result["modification"] is None


def test_safeguard_e_is_unchanged_percent_semantics():
    result = evaluate_safeguard_e({"P1": 0.5}, {"resource_rents_pct_gdp": 38.83})
    assert result["triggered"] is True
    assert result["tier"] == "E-2 (SEVERE)"
