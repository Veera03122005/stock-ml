"""A4 Accept test: verify order engine math on 3 hand-calculated cases."""

from backend.ml.orders import calculate_order_line


def test_case1_perishable_chicken_ignores_closing_and_rounds_to_half_kg():
    # need = 36.0 + 2.0 = 38.0
    # safety = 0.84 * 4.0 * sqrt(1) = 3.36
    # usable_stock = 0.0 (shelf_life_days == 1)
    # raw = 41.36 -> round up to 0.5 kg step = 41.5
    line = calculate_order_line(
        item_id=1,
        item_name="Chicken",
        unit="kg",
        shelf_life_days=1,
        delivery_gap_days=1,
        cost_per_unit=240.0,
        forecast_consumptions=[36.0],
        predicted_wastes=[2.0],
        sigma_forecast=4.0,
        latest_closing=5.0,
    )
    assert line["cover_days"] == 1
    assert line["need"] == 38.0
    assert line["safety"] == 3.36
    assert line["usable_stock"] == 0.0
    assert line["order_qty"] == 41.5
    assert line["order_value"] == 9960.0


def test_case2_semiperishable_tomato_subtracts_expired_and_usable_stock():
    # need = (14.0 + 15.0) + (0.6 + 0.7) = 30.3
    # safety = 1.28 * 2.0 * sqrt(2) = 3.62
    # usable_stock = 12.0 - 2.0 = 10.0
    # raw = 30.3 + 3.62 - 10.0 = 23.92 -> round up to 0.5 kg step = 24.0
    line = calculate_order_line(
        item_id=8,
        item_name="Tomato",
        unit="kg",
        shelf_life_days=5,
        delivery_gap_days=2,
        cost_per_unit=38.0,
        forecast_consumptions=[14.0, 15.0],
        predicted_wastes=[0.6, 0.7],
        sigma_forecast=2.0,
        latest_closing=12.0,
        expired_stock=2.0,
    )
    assert line["cover_days"] == 2
    assert line["need"] == 30.3
    assert line["safety"] == 3.62
    assert line["usable_stock"] == 10.0
    assert line["order_qty"] == 24.0
    assert line["order_value"] == 912.0


def test_case3_staple_eggs_and_oil_unit_step_and_zero_clamp():
    # Eggs (pcs, step=1): need = 3*140 + 3*4.2 = 432.6, safety = 1.28*10*sqrt(3)=22.17
    # usable = 60.0 -> raw = 394.77 -> round up to 1 pc = 395.0
    eggs = calculate_order_line(
        item_id=4,
        item_name="Eggs",
        unit="pcs",
        shelf_life_days=7,
        delivery_gap_days=3,
        cost_per_unit=7.0,
        forecast_consumptions=[140.0, 140.0, 140.0],
        predicted_wastes=[4.2, 4.2, 4.2],
        sigma_forecast=10.0,
        latest_closing=60.0,
    )
    assert eggs["need"] == 432.6
    assert eggs["safety"] == 22.17
    assert eggs["usable_stock"] == 60.0
    assert eggs["order_qty"] == 395.0
    assert eggs["order_value"] == 2765.0

    # Oil (L) with excess stock clamps to 0.0
    oil = calculate_order_line(
        item_id=6,
        item_name="Cooking oil",
        unit="L",
        shelf_life_days=90,
        delivery_gap_days=7,
        cost_per_unit=145.0,
        forecast_consumptions=[9.0] * 7,
        predicted_wastes=[0.5] * 7,
        sigma_forecast=1.0,
        latest_closing=80.0,
    )
    assert oil["order_qty"] == 0.0
    assert oil["order_value"] == 0.0
