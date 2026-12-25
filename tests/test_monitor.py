import numpy as np
import pytest

from rollcall import monitor


def test_psi_zero_for_same_distribution():
    rng = np.random.default_rng(0)
    x = rng.normal(size=20000)
    e = monitor.edges(x)
    assert monitor.psi(monitor.shares(x, e), monitor.shares(rng.normal(size=20000), e)) < 0.01


def test_psi_known_shift():
    # Two bins, 50/50 against 25/75: (0.25-0.5)ln(0.5) + (0.75-0.5)ln(1.5) = 0.2747
    assert monitor.psi(np.array([0.5, 0.5]), np.array([0.25, 0.75])) == pytest.approx(0.27465, abs=1e-4)


def test_psi_mean_shift_is_red():
    rng = np.random.default_rng(1)
    x = rng.normal(size=20000)
    e = monitor.edges(x)
    v = monitor.psi(monitor.shares(x, e), monitor.shares(x + 1, e))
    assert monitor.band(v) == "red"


def test_discrete_values_and_missing_bin():
    e = monitor.edges(np.array([0, 0, 0, 0, 1, 1, 2, 2, 2, 5.0]))
    s = monitor.shares(np.array([0, 1, 2, 5, np.nan]), e)
    assert s.sum() == pytest.approx(1) and s[-1] == pytest.approx(0.2)


def test_bands():
    assert [monitor.band(x) for x in (0.05, 0.1, 0.25, 0.3)] == ["green", "amber", "amber", "red"]
    assert monitor.calib_band(1.0) == "green" and monitor.calib_band(1.2) == "amber"
