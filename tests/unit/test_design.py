from decimal import Decimal

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from bookshop import pricing
from bookshop.pricing import Line, RuleViolation


@pytest.mark.parametrize(
    ("offset", "free"),
    [
        pytest.param(Decimal("-0.01"), False, marks=pytest.mark.tc("TC-002"), id="paid"),
        pytest.param(Decimal("0.00"), True, marks=pytest.mark.tc("TC-001"), id="free"),
        pytest.param(Decimal("0.01"), True, marks=pytest.mark.tc("TC-003"), id="above"),
    ],
)
def test_free_delivery_boundary(params, offset, free):
    goods_total = Decimal(params.free_delivery_from) + offset
    expected_cost = (
        Decimal("0.00")
        if free
        else Decimal(params.delivery_fee).quantize(Decimal("0.01"))
    )
    assert pricing.delivery_cost(goods_total, "courier", params) == expected_cost


@pytest.mark.parametrize(
    ("loyalty", "bulk", "promo"),
    [
        pytest.param("gold", True, True, marks=pytest.mark.tc("TC-004"), id="dt_gold_all"),
        pytest.param("none", False, True, marks=pytest.mark.tc("TC-005"), id="dt_none_promo"),
        pytest.param("silver", False, True, marks=pytest.mark.tc("TC-010"), id="dt_silver_promo"),
        pytest.param("silver", True, False, marks=pytest.mark.tc("TC-011"), id="dt_silver_bulk"),
        pytest.param("gold", True, False, marks=pytest.mark.tc("TC-012"), id="dt_gold_bulk"),
    ],
)
def test_discount_decision_table(params, loyalty, bulk, promo):
    count = params.bulk_qty if bulk else 1
    base = {
        "none": 0,
        "silver": params.silver_pct,
        "gold": params.gold_pct,
    }[loyalty]
    expected = base
    if bulk:
        expected += params.bulk_pct
    if promo:
        expected += params.promo_pct
    expected = min(expected, params.max_discount_pct)

    result = pricing.discount_percent(loyalty, count, promo, params)
    assert result == expected


@pytest.mark.parametrize(
    ("promo", "expected"),
    [
        pytest.param("WRONG", RuleViolation, marks=pytest.mark.tc("TC-003"), id="ep_unknown"),
        pytest.param("   ", False, marks=pytest.mark.tc("TC-018"), id="ep_empty"),
        pytest.param(None, False, marks=pytest.mark.tc("TC-016"), id="ep_none"),
    ],
)
def test_promo_equivalence_classes(params, promo, expected):
    if expected == RuleViolation:
        with pytest.raises(RuleViolation):
            pricing.promo_applies(promo, Decimal(params.promo_min), params)
    else:
        assert pricing.promo_applies(promo, Decimal(params.promo_min), params) is expected


prices = st.decimals(
    min_value=Decimal("1.00"),
    max_value=Decimal("5000.00"),
    places=2,
    allow_nan=False,
    allow_infinity=False,
)
qtys = st.integers(min_value=1, max_value=10)


@settings(max_examples=200, derandomize=True)
@given(price=prices, qty=qtys)
def test_total_consistency_property(params, price, qty):
    qty = min(qty, params.max_qty)
    lines = [Line(book_id=1, price=price, qty=qty)]
    quote = pricing.calculate(lines, params, delivery="courier")
    assert quote.total == quote.subtotal - quote.discount + quote.delivery_cost


@pytest.mark.tc("TC-004")
@settings(max_examples=200, derandomize=True)
@given(
    loyalty=st.sampled_from(["none", "silver", "gold"]),
    count=st.integers(min_value=1, max_value=20),
    promo=st.booleans(),
)
def test_discount_never_exceeds_maximum(params, loyalty, count, promo):
    result = pricing.discount_percent(loyalty, count, promo, params)
    assert 0 <= result <= params.max_discount_pct
