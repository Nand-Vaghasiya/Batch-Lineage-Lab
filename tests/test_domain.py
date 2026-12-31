"""No database needed. Candidate scope must match an independent fixed point."""

import pytest
from hypothesis import given
from hypothesis import strategies as st

from apps.api.domain import Conflict, check_transform, descendants


@given(st.sets(st.tuples(st.integers(0, 29), st.integers(0, 29)), max_size=80))
def test_reachable_once(pairs):
    edges = [(str(a), str(b)) for a, b in pairs if a < b]
    expected = {"0"}
    while True:
        new = expected | {b for a, b in edges if a in expected}
        if expected == new:
            break
        expected = new
    assert descendants("0", edges) == expected


def test_merge_includes_all_output_without_recalling_second_parent():
    assert descendants(
        "in", [("in", "a"), ("in", "b"), ("a", "c"), ("b", "c"), ("other", "c")]
    ) == {"in", "a", "b", "c"}


def test_bad_cycle_cannot_hang():
    assert descendants("a", [("a", "b"), ("b", "a")]) == {"a", "b"}


def test_no_split_overdraw_or_reuse():
    check_transform([("A", 4)], [("B", 1), ("C", 3)])
    check_transform([("B", 1), ("C", 3)], [("D", 4)])
    for outputs in (
        [("B", 3), ("C", 2)],
        [("A", 1), ("C", 3)],
        [("B", 1), ("B", 3)],
        [("B", 4)],
    ):
        with pytest.raises(Conflict):
            check_transform([("A", 4)], outputs)


@pytest.mark.parametrize("override", ["PGHOSTADDR", "PGSERVICE"])
def test_database_env_cannot_override_loopback(monkeypatch, override):
    from apps.api.db import connect

    monkeypatch.setenv("APP_ENV", "test")
    monkeypatch.setenv("DATABASE_URL", "postgresql://127.0.0.1/test")
    monkeypatch.setenv(override, "external")
    with pytest.raises(RuntimeError, match="isolated local"):
        connect()
