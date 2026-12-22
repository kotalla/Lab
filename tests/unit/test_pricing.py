from decimal import Decimal

import pytest

from bookshop import pricing
from bookshop.pricing import Line, RuleViolation


def test_check_lines_valid(params):
    lines = [(1, 1), (2, params.max_qty)]
    assert pricing.check_lines(lines, params) is None


def test_check_lines_empty(params):
    with pytest.raises(RuleViolation, match="В заказе должна быть хотя бы одна позиция"):
        pricing.check_lines([], params)


def test_check_lines_too_many_items(params):
    lines = [(i, 1) for i in range(params.max_items + 1)]
    with pytest.raises(RuleViolation):
        pricing.check_lines(lines, params)


def test_check_lines_duplicate_isbn(params):
    with pytest.raises(RuleViolation):
        pricing.check_lines([(1, 1), (1, 2)], params)


def test_check_lines_qty_zero(params):
    with pytest.raises(RuleViolation):
        pricing.check_lines([(1, 0)], params)


def test_check_lines_boundary_qty(params):
    pricing.check_lines([(1, params.max_qty)], params)


def test_check_lines_qty_above_maximum(params):
    with pytest.raises(RuleViolation):
        pricing.check_lines([(1, params.max_qty + 1)], params)


def test_loyalty_percent_none(params):
    assert pricing.loyalty_percent("none", params) == 0


def test_loyalty_percent_silver(params):
    assert pricing.loyalty_percent("silver", params) == params.silver_pct


def test_loyalty_percent_gold(params):
    assert pricing.loyalty_percent("gold", params) == params.gold_pct


def test_loyalty_percent_invalid(params):
    with pytest.raises(RuleViolation, match="Неизвестный уровень карты"):
        pricing.loyalty_percent("platinum", params)


def test_bulk_percent_under(params):
    assert pricing.bulk_percent(params.bulk_qty - 1, params) == 0


def test_bulk_percent_exact(params):
    assert pricing.bulk_percent(params.bulk_qty, params) == params.bulk_pct


def test_promo_valid(params):
    assert pricing.promo_applies(
        params.promo_code, Decimal(params.promo_min + 500), params
    ) is True


def test_promo_valid_case_insensitive_and_trimmed(params):
    assert pricing.promo_applies(
        f"  {params.promo_code.lower()}  ", Decimal(params.promo_min), params
    ) is True


def test_promo_below_min(params):
    with pytest.raises(RuleViolation):
        pricing.promo_applies(
            params.promo_code, Decimal(params.promo_min - 1), params
        )


def test_promo_empty_string_is_same_as_absence(params):
    assert pricing.promo_applies("   ", Decimal(params.promo_min), params) is False


def test_promo_none(params):
    assert pricing.promo_applies(None, Decimal(params.promo_min), params) is False


def test_discount_percent_no_promo(params):
    expected = min(
        params.gold_pct + params.bulk_pct,
        params.max_discount_pct,
    )
    assert pricing.discount_percent(
        "gold", params.bulk_qty, False, params
    ) == expected


def test_discount_percent_with_promo(params):
    expected = min(
        params.gold_pct + params.bulk_pct + params.promo_pct,
        params.max_discount_pct,
    )
    assert pricing.discount_percent(
        "gold", params.bulk_qty, True, params
    ) == expected


def test_discount_amount_rounds_half_kopeck_up():
    assert pricing.discount_amount(Decimal("0.05"), 10) == Decimal("0.01")


def test_discount_amount_rounding_int():
    assert pricing.discount_amount(Decimal("1000"), 33) == Decimal("330.00")


def test_delivery_courier_free_at_boundary(params):
    assert pricing.delivery_cost(
        Decimal(params.free_delivery_from), "courier", params
    ) == Decimal("0.00")


def test_delivery_courier_paid_below_boundary(params):
    assert pricing.delivery_cost(
        Decimal(params.free_delivery_from) - Decimal("0.01"), "courier", params
    ) == Decimal(params.delivery_fee).quantize(Decimal("0.01"))


def test_delivery_pickup(params):
    assert pricing.delivery_cost(Decimal("100"), "pickup", params) == Decimal("0.00")


def test_delivery_invalid_method(params):
    with pytest.raises(RuleViolation, match="Неизвестный способ доставки"):
        pricing.delivery_cost(Decimal("100"), "drone", params)


def test_subtotal_rounding():
    lines = [
        Line(book_id=1, price=Decimal("10.333"), qty=1),
        Line(book_id=2, price=Decimal("20.666"), qty=1),
    ]
    assert pricing.subtotal(lines) == Decimal("31.00")


def test_items_count():
    lines = [
        Line(book_id=1, price=Decimal("10"), qty=2),
        Line(book_id=2, price=Decimal("20"), qty=3),
    ]
    assert pricing.items_count(lines) == 5


def test_calculate_rejects_qty_above_maximum(params):
    lines = [
        Line(book_id=1, price=Decimal("250"), qty=params.max_qty + 1)
    ]
    with pytest.raises(RuleViolation, match="Количество одной книги"):
        pricing.calculate(lines, params)


def test_calculate_full_valid_qty(params):
    qty = params.max_qty
    unit_price = max(Decimal("250"), Decimal(params.promo_min) / qty)
    lines = [Line(book_id=1, price=unit_price, qty=qty)]
    result = pricing.calculate(
        lines,
        params,
        loyalty="gold",
        promo_code=params.promo_code,
        delivery="courier",
    )
    assert isinstance(result, pricing.Quote)
    assert result.subtotal >= params.promo_min
    assert result.total > 0
