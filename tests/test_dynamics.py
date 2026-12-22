"""Numerical invariants for the standalone V3 stress tests."""
from math import isclose

import pytest

from tools.audit_dynamics import (LAWS, EMPTY, SUCCESS, CRUSH, cases, simulate,
                                  pulse_test, populations, update)


@pytest.mark.parametrize("law", LAWS)
def test_no_experience_and_strict_origin(law):
    assert update(.15, EMPTY, law) == .15
    assert update(0, SUCCESS, law, strict=True) == 0
    for seq in cases().values():
        assert all(0 <= d <= 1 for d in simulate(.15, seq, law, .08))


def test_equal_evidence_growth_has_an_analytic_check():
    path = simulate(.15, [(.4,.4)]*400, "resist")
    assert all(isclose(d, min(1, .15 * 1.008**t)) for t,d in enumerate(path))
    assert path.index(1.) == 239
    assert update(.99, CRUSH, "resist") < .99
    assert update(1., CRUSH, "resist") == 1.


def test_soft_boundary_loses_resolution_before_one():
    d = simulate(.15, [(.4,.4)]*4000, "soft")[-1]
    assert .99 < d < 1
    assert update(d, CRUSH, "soft") == d


def test_population_and_pulse_design():
    rows = populations()
    assert len(rows) == 4*3*128
    assert all(0 <= r["axis0"] <= 1 for r in rows)
    for r in pulse_test():
        if not r["k"]:
            assert r["linear"] == r["log_stimulus"] == r["log_value"]
