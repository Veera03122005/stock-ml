# SmartStock AI — Evaluation Results

> **Synthetic Data Statement:** The 200-day demo restaurant history (`2026-05-01` → `2026-11-16`, `SEED=42`) is **synthetic**. Open-Meteo archive weather and Indian holiday schedules are **real**. Models were trained only on days `1..160` of the demo restaurant (`SEED=42`), and walk-forward test metrics were computed over the held-out 40-day test window (`2026-10-08` → `2026-11-16`). Predicted waste is excluded from order quantities (`need = Σ forecast consumption`) and used solely for prep-reduction guidance.

## 1. Consumption Forecast Metrics (`forecast_metrics.csv`)

Across all 8 items (avoiding mixed-unit MAE/RMSE totals), `xgb_pooled` achieved a macro-average WAPE of **6.01%** (vs `ma7` **10.07%**, `seasonal_naive` **8.16%**, `naive` **12.32%**) and an INR-weighted WAPE of **5.32%** (vs `ma7` **6.90%**, `seasonal_naive` **6.89%**). Over 1,000 test-day bootstrap resamples, the macro-WAPE difference vs best baseline (`seasonal_naive`) is **-2.15 pp** (95% CI: **[-2.91, -1.46] pp**). Where `xgb_pooled` did **not** beat the best baseline: Mutton (5.36% vs ma7 4.60%), Fish (4.28% vs naive 4.08%).

| item | unit | model | n | mae | rmse | wape |
| --- | --- | --- | --- | --- | --- | --- |
| Chicken | kg | naive | 40 | 2.9875 | 4.1072 | 0.0829 |
| Chicken | kg | seasonal_naive | 40 | 2.1875 | 2.9591 | 0.0607 |
| Chicken | kg | ma7 | 40 | 2.3321 | 3.0335 | 0.0647 |
| Chicken | kg | xgb_pooled | 40 | 1.6764 | 2.3479 | 0.0465 |
| Mutton | kg | naive | 36 | 1.0278 | 1.2802 | 0.0682 |
| Mutton | kg | seasonal_naive | 36 | 1.0139 | 1.4313 | 0.0673 |
| Mutton | kg | ma7 | 36 | 0.6925 | 0.9816 | 0.046 |
| Mutton | kg | xgb_pooled | 36 | 0.8079 | 1.0771 | 0.0536 |
| Eggs | pcs | naive | 39 | 21.2821 | 28.8222 | 0.1299 |
| Eggs | pcs | seasonal_naive | 39 | 15.5641 | 18.7978 | 0.095 |
| Eggs | pcs | ma7 | 39 | 16.8755 | 23.0109 | 0.103 |
| Eggs | pcs | xgb_pooled | 39 | 9.9049 | 12.0732 | 0.0605 |
| Rice | kg | naive | 39 | 4.8974 | 7.243 | 0.1517 |
| Rice | kg | seasonal_naive | 39 | 3.5769 | 4.8852 | 0.1108 |
| Rice | kg | ma7 | 39 | 4.0 | 5.5807 | 0.1239 |
| Rice | kg | xgb_pooled | 39 | 2.3695 | 3.2763 | 0.0734 |
| MACRO_AVG | mixed | naive | 312 |  |  | 0.1232 |
| INR_WEIGHTED | INR | naive | 312 |  |  | 0.0871 |
| MACRO_AVG | mixed | seasonal_naive | 312 |  |  | 0.0816 |
| INR_WEIGHTED | INR | seasonal_naive | 312 |  |  | 0.0689 |
| MACRO_AVG | mixed | ma7 | 312 |  |  | 0.1007 |
| INR_WEIGHTED | INR | ma7 | 312 |  |  | 0.069 |
| MACRO_AVG | mixed | xgb_pooled | 312 |  |  | 0.0601 |
| INR_WEIGHTED | INR | xgb_pooled | 312 |  |  | 0.0532 |

## 2. Waste Prediction Metrics (`waste_metrics.csv`)

On daily waste prediction, `xgb_pooled` achieved a macro-average WAPE of **63.14%** (vs `ma7` **69.81%**, `naive_yesterday` **73.06%**) and an INR-weighted WAPE of **73.40%** (vs `ma7` **82.74%**). Because synthetic waste includes unforecastable 3% random handling spikes (10–25%) and carryover noise, `xgb_pooled` did **not** beat the best baseline on: Mutton (71.59% vs ma7 67.38%), Cooking oil (114.50% vs naive_yesterday 112.50%), Tomato (38.44% vs naive_yesterday 26.53%).

| item | unit | model | n | mae | rmse | wape |
| --- | --- | --- | --- | --- | --- | --- |
| Chicken | kg | naive_yesterday | 40 | 2.525 | 4.1548 | 1.1285 |
| Chicken | kg | ma7 | 40 | 2.3214 | 2.9711 | 1.0375 |
| Chicken | kg | xgb_pooled | 40 | 1.7557 | 2.5169 | 0.7847 |
| Mutton | kg | naive_yesterday | 36 | 0.6667 | 1.1365 | 0.7164 |
| Mutton | kg | ma7 | 36 | 0.627 | 0.858 | 0.6738 |
| Mutton | kg | xgb_pooled | 36 | 0.6662 | 0.9262 | 0.7159 |
| Eggs | pcs | naive_yesterday | 39 | 4.2051 | 9.078 | 0.5857 |
| Eggs | pcs | ma7 | 39 | 3.3004 | 6.8892 | 0.4597 |
| Eggs | pcs | xgb_pooled | 39 | 3.1304 | 6.4633 | 0.436 |
| Rice | kg | naive_yesterday | 39 | 0.4359 | 0.6097 | 0.3269 |
| Rice | kg | ma7 | 39 | 0.3938 | 0.4816 | 0.2953 |
| Rice | kg | xgb_pooled | 39 | 0.3422 | 0.4242 | 0.2567 |
| MACRO_AVG | mixed | naive_yesterday | 312 |  |  | 0.7306 |
| INR_WEIGHTED | INR | naive_yesterday | 312 |  |  | 0.8755 |
| MACRO_AVG | mixed | ma7 | 312 |  |  | 0.6981 |
| INR_WEIGHTED | INR | ma7 | 312 |  |  | 0.8274 |
| MACRO_AVG | mixed | xgb_pooled | 312 |  |  | 0.6314 |
| INR_WEIGHTED | INR | xgb_pooled | 312 |  |  | 0.734 |

## 3. Real Cold-Start on Seed-7 Restaurant (`cold_start.csv`)

Training `xgb_pooled` strictly on the `seed=42` demo restaurant and evaluating with zero retraining on the independent `seed=7` restaurant (factors perturbed `±20%`), giving the models only that new restaurant's first `14`, `30`, and `60` days of history before walking forward 40 days: `xgb_pooled` achieved **5.59%** INR-weighted WAPE at 14 days (vs `ma7` **8.12%**, `seasonal_naive` **7.55%**; 14-day macro-WAPE difference vs `seasonal_naive`: **-1.74 pp**, 95% CI **[-2.47, -1.02] pp**), **5.51%** at 30 days (vs `ma7` **7.88%**, `seasonal_naive` **7.58%**), and **5.64%** at 60 days (vs `ma7` **8.55%**, `seasonal_naive` **7.61%**). Because each history length evaluates a shifted seasonal window, compare models **within** each row rather than across rows.

| history_days | eval_window | model | n | macro_wape | inr_weighted_wape |
| --- | --- | --- | --- | --- | --- |
| 14 | 2026-05-15..2026-06-23 | seasonal_naive | 309 | 0.0737 | 0.0755 |
| 14 | 2026-05-15..2026-06-23 | ma7 | 309 | 0.1081 | 0.0812 |
| 14 | 2026-05-15..2026-06-23 | xgb_pooled | 309 | 0.0563 | 0.0559 |
| 30 | 2026-05-31..2026-07-09 | seasonal_naive | 311 | 0.0784 | 0.0758 |
| 30 | 2026-05-31..2026-07-09 | ma7 | 311 | 0.109 | 0.0788 |
| 30 | 2026-05-31..2026-07-09 | xgb_pooled | 311 | 0.0578 | 0.0551 |
| 60 | 2026-06-30..2026-08-08 | seasonal_naive | 311 | 0.0842 | 0.0761 |
| 60 | 2026-06-30..2026-08-08 | ma7 | 311 | 0.1206 | 0.0855 |
| 60 | 2026-06-30..2026-08-08 | xgb_pooled | 311 | 0.0627 | 0.0564 |

## 4. Order Simulation in INR (`order_simulation.csv`)

Here `stockout_days` is the count of item-days with `available < demand`, `short_qty` is total unmet units, `waste_cost = waste_qty × cost_per_unit`, and `stockout_cost = short_qty × (cost_per_unit × 0.60)` (lost-margin assumption). Under the `0.60x` margin assumption, SmartStock with validation-selected global `z=0.0` (`smartstock_best_z_0.0`) achieved **lower waste cost** (**₹40,463.54** vs `last_week_avg_baseline` **₹65,301.17**), **more stockout days** (**78** vs **37**), higher stockout cost (**₹16,123.80** vs **₹6,643.09**), and **lower total cost** (**₹56,587.34** vs **₹71,944.26**). The per-item validation-selected variant (`smartstock_per_item_z`) achieved **₹54,079.70** total cost (**₹41,692.89** waste + **₹12,386.81** stockout, **46** stockout days). In contrast, the un-tuned heuristic (`smartstock_heuristic_z`, `z=0.84/1.28`) **lost** to the baseline on total cost (**₹85,908.46** vs **₹71,944.26**) because its higher safety stock inflated perishable waste cost to **₹83,379.01** (even though it reduced stockout days to **12**).

| policy | item | unit | test_days | total_demand | total_served | fill_rate | stockout_days | short_qty | total_waste_qty | waste_cost | stockout_cost | total_cost |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| smartstock_best_z_0.0 | TOTAL_INR | INR | 40 |  |  |  | 78 | 440.99 |  | 40463.54 | 16123.8 | 56587.34 |
| smartstock_per_item_z | TOTAL_INR | INR | 40 |  |  |  | 46 | 127.04 |  | 41692.89 | 12386.81 | 54079.7 |
| smartstock_heuristic_z | TOTAL_INR | INR | 40 |  |  |  | 12 | 37.11 |  | 83379.01 | 2529.45 | 85908.46 |
| last_week_avg_baseline | TOTAL_INR | INR | 40 |  |  |  | 37 | 388.11 |  | 65301.17 | 6643.09 | 71944.26 |

## 5. Service-Level Sweep (`order_tradeoff.csv`)

Sweeping `z` across `[0, 0.25, 0.5, 0.75, 1.0, 1.28, 1.5]` strictly on the 20-day **validation** window (`2026-09-18..2026-10-07`) at `0.60x` margin selected `z = 0.0` (`val_total_cost = ₹23,801.97`). Raising `z` monotonically reduces `test_short_qty` and `test_stockout_days`, but for `z >= 0.75` the extra safety buffer causes `test_total_cost` to exceed the `last_week_avg_baseline` (**₹71,944.26**) because 1-day perishable spoilage costs outweigh the `0.60x` stockout penalty.

| policy | z | val_waste_cost | val_stockout_cost | val_total_cost | val_stockout_days | val_short_qty | test_waste_cost | test_stockout_cost | test_total_cost | test_stockout_days | test_short_qty | selected_on_val |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| smartstock_sweep | 0.0 | 14579.87 | 9222.1 | 23801.97 | 43 | 186.49 | 40463.54 | 16123.8 | 56587.34 | 78 | 440.99 | True |
| smartstock_sweep | 0.25 | 18700.03 | 6607.03 | 25307.06 | 37 | 122.63 | 49835.13 | 10546.43 | 60381.56 | 56 | 298.48 | False |
| smartstock_sweep | 0.5 | 24007.87 | 3269.5 | 27277.37 | 22 | 74.23 | 65497.26 | 6351.3 | 71848.56 | 37 | 186.16 | False |
| smartstock_sweep | 0.75 | 31244.73 | 1687.94 | 32932.67 | 13 | 37.97 | 78488.52 | 3983.02 | 82471.54 | 22 | 115.71 | False |
| smartstock_sweep | 1.0 | 39293.05 | 1121.04 | 40414.09 | 9 | 16.64 | 93550.17 | 2251.95 | 95802.12 | 11 | 65.14 | False |
| smartstock_sweep | 1.28 | 48149.27 | 202.06 | 48351.33 | 2 | 2.43 | 113119.21 | 1337.85 | 114457.06 | 5 | 31.89 | False |
| smartstock_sweep | 1.5 | 54745.99 | 105.7 | 54851.69 | 2 | 1.34 | 126633.81 | 1044.31 | 127678.12 | 3 | 23.87 | False |
| last_week_avg_baseline | baseline | 29055.21 | 2332.41 | 31387.62 | 19 | 117.9 | 65301.17 | 6643.09 | 71944.26 | 37 | 388.11 | False |

## 6. Margin Sensitivity (`order_sensitivity.csv`)

Varying the dish-based `lost_margin` multiplier across `[0.6, 1.0, 1.5, 2.0, 2.5] × cost_per_unit` and re-selecting `z` strictly on the **validation** window for each multiplier shows that `smartstock_global_z` beats `last_week_avg_baseline` clearly only at `0.6x` (**-21.3%**, i.e. ~−21%) and stays within `~1%` of the baseline (within **±1.1%**, practically a tie) from `1.0x` to `2.5x`, whereas `smartstock_per_item_z` beats the baseline by **6–25%** across every multiplier (**₹-17,875.65** at `0.6x`, 95% CI **[₹-27,099.34, ₹-9,518.89]**; **₹-4,966.64** at `1.5x`, 95% CI **[₹-15,934.73, ₹+4,251.41]**). The 1.5x interval includes zero, so the cost reduction at that margin is not statistically significant over the 40-day test window. Per-item validation keeps selected `z` low (**0.0–0.5**) for 1-day-shelf proteins (`Chicken`, `Mutton`, `Fish`) and higher (**0.5–1.5**, specifically **1.0–1.5** on Eggs, Cooking oil, Onion, Tomato) for longer-shelf items. The un-tuned heuristic (`smartstock_heuristic_z`) loses to the baseline at every tested multiplier (smartstock_heuristic_z at 0.6x (₹85,908.46 vs baseline ₹71,944.26); smartstock_heuristic_z at 1.0x (₹87,594.77 vs baseline ₹76,373.00); smartstock_heuristic_z at 1.5x (₹89,702.65 vs baseline ₹81,908.92); smartstock_heuristic_z at 2.0x (₹91,810.53 vs baseline ₹87,444.83); smartstock_heuristic_z at 2.5x (₹93,918.41 vs baseline ₹92,980.75)).

| margin_multiplier | policy | selected_z | test_waste_cost | test_stockout_cost | test_stockout_days | test_short_qty | test_total_cost |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 0.6 | smartstock_global_z | 0.0 | 40463.54 | 16123.8 | 78 | 440.99 | 56587.34 |
| 0.6 | smartstock_per_item_z | Ch:0.0,Mu:0.0,Fi:0.0,Eg:1.0,Ri:0.5,Co:1.0,On:1.28,To:1.5 | 41692.89 | 12386.81 | 46 | 127.04 | 54079.7 |
| 0.6 | smartstock_heuristic_z | 0.84/1.28 | 83379.01 | 2529.45 | 12 | 37.11 | 85908.46 |
| 0.6 | last_week_avg_baseline | baseline | 65301.17 | 6643.09 | 37 | 388.11 | 71944.26 |
| 1.0 | smartstock_global_z | 0.5 | 65497.26 | 10585.52 | 37 | 186.16 | 76082.78 |
| 1.0 | smartstock_per_item_z | Ch:0.0,Mu:0.5,Fi:0.0,Eg:1.28,Ri:0.5,Co:1.28,On:1.28,To:1.5 | 52124.53 | 15062.88 | 35 | 98.66 | 67187.41 |
| 1.0 | smartstock_heuristic_z | 0.84/1.28 | 83379.01 | 4215.76 | 12 | 37.11 | 87594.77 |
| 1.0 | last_week_avg_baseline | baseline | 65301.17 | 11071.83 | 37 | 388.11 | 76373.0 |
| 1.5 | smartstock_global_z | 0.5 | 65497.26 | 15878.28 | 37 | 186.16 | 81375.54 |
| 1.5 | smartstock_per_item_z | Ch:0.5,Mu:0.5,Fi:0.0,Eg:1.28,Ri:0.5,Co:1.28,On:1.28,To:1.5 | 61225.33 | 15725.52 | 24 | 79.58 | 76950.85 |
| 1.5 | smartstock_heuristic_z | 0.84/1.28 | 83379.01 | 6323.64 | 12 | 37.11 | 89702.65 |
| 1.5 | last_week_avg_baseline | baseline | 65301.17 | 16607.75 | 37 | 388.11 | 81908.92 |
| 2.0 | smartstock_global_z | 0.5 | 65497.26 | 21171.04 | 37 | 186.16 | 86668.3 |
| 2.0 | smartstock_per_item_z | Ch:0.5,Mu:0.5,Fi:0.0,Eg:1.28,Ri:0.5,Co:1.28,On:1.28,To:1.5 | 61225.33 | 20967.36 | 24 | 79.58 | 82192.69 |
| 2.0 | smartstock_heuristic_z | 0.84/1.28 | 83379.01 | 8431.52 | 12 | 37.11 | 91810.53 |
| 2.0 | last_week_avg_baseline | baseline | 65301.17 | 22143.66 | 37 | 388.11 | 87444.83 |
| 2.5 | smartstock_global_z | 0.5 | 65497.26 | 26463.79 | 37 | 186.16 | 91961.05 |
| 2.5 | smartstock_per_item_z | Ch:0.5,Mu:0.5,Fi:0.0,Eg:1.28,Ri:0.5,Co:1.28,On:1.28,To:1.5 | 61225.33 | 26209.2 | 24 | 79.58 | 87434.53 |
| 2.5 | smartstock_heuristic_z | 0.84/1.28 | 83379.01 | 10539.4 | 12 | 37.11 | 93918.41 |
| 2.5 | last_week_avg_baseline | baseline | 65301.17 | 27679.58 | 37 | 388.11 | 92980.75 |

## 7. Robustness Under ±20% Factor Shift (`robustness.csv`)

Testing the unchanged `seed=42` `xgb_pooled` model (zero retraining) over the 40-day test window (`2026-10-08..2026-11-16`) of the `seed=7` restaurant (`dow_mult=1.05`, `holiday_mult=1.1589`, `weather_mult=1.1103`, `sigma_mult=0.8901`) yielded **5.38%** macro WAPE and **4.90%** INR-weighted WAPE, outperforming `ma7` (**6.86%** INR-weighted), `seasonal_naive` (**6.30%** INR-weighted), and `naive` (**8.14%** INR-weighted). The 1,000-resample test-day macro-WAPE difference vs `seasonal_naive` is **-2.30 pp** (95% CI: **[-3.11, -1.50] pp**).

| item | unit | model | n | mae | rmse | wape |
| --- | --- | --- | --- | --- | --- | --- |
| Chicken | kg | naive | 40 | 2.7 | 3.8161 | 0.0738 |
| Chicken | kg | seasonal_naive | 40 | 2.2125 | 2.9358 | 0.0605 |
| Chicken | kg | ma7 | 40 | 2.2054 | 2.9 | 0.0603 |
| Chicken | kg | xgb_pooled | 40 | 1.8466 | 2.3333 | 0.0505 |
| Mutton | kg | naive | 40 | 0.9 | 1.2042 | 0.058 |
| Mutton | kg | seasonal_naive | 40 | 0.8125 | 1.0216 | 0.0523 |
| Mutton | kg | ma7 | 40 | 0.7536 | 0.8893 | 0.0485 |
| Mutton | kg | xgb_pooled | 40 | 0.6975 | 0.8463 | 0.0449 |
| Eggs | pcs | naive | 40 | 23.525 | 31.1933 | 0.1478 |
| Eggs | pcs | seasonal_naive | 40 | 15.225 | 19.7415 | 0.0956 |
| Eggs | pcs | ma7 | 40 | 19.8 | 24.75 | 0.1244 |
| Eggs | pcs | xgb_pooled | 40 | 10.854 | 13.7859 | 0.0682 |
| Rice | kg | naive | 40 | 5.0 | 6.7324 | 0.1538 |
| Rice | kg | seasonal_naive | 40 | 2.7 | 3.1839 | 0.0831 |
| Rice | kg | ma7 | 40 | 4.1964 | 5.3199 | 0.1291 |
| Rice | kg | xgb_pooled | 40 | 1.7829 | 2.2516 | 0.0549 |
| MACRO_AVG | mixed | naive | 311 |  |  | 0.1154 |
| INR_WEIGHTED | INR | naive | 311 |  |  | 0.0814 |
| MACRO_AVG | mixed | seasonal_naive | 311 |  |  | 0.0767 |
| INR_WEIGHTED | INR | seasonal_naive | 311 |  |  | 0.063 |
| MACRO_AVG | mixed | ma7 | 311 |  |  | 0.0974 |
| INR_WEIGHTED | INR | ma7 | 311 |  |  | 0.0686 |
| MACRO_AVG | mixed | xgb_pooled | 311 |  |  | 0.0538 |
| INR_WEIGHTED | INR | xgb_pooled | 311 |  |  | 0.049 |

## 8. Bootstrap 95% Confidence Intervals (`bootstrap_ci.csv`)

Computed via 1,000 day-level bootstrap resamples (`seed=42`) over each evaluation window (`xgb_pooled - best_baseline` for macro WAPE; `smartstock_per_item_z - last_week_avg_baseline` for 40-day total INR cost):

| comparison | window | metric | unit | n_days | n_boot | seed | point_diff | ci_95_low | ci_95_high |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| main_test_macro_wape | 2026-10-08..2026-11-16 | macro_wape_diff (xgb_pooled - seasonal_naive) | ratio | 40 | 1000 | 42 | -0.0215 | -0.0291 | -0.0146 |
| cold_start_14d_macro_wape | 2026-05-15..2026-06-23 | macro_wape_diff (xgb_pooled - seasonal_naive) | ratio | 40 | 1000 | 42 | -0.0174 | -0.0247 | -0.0102 |
| robustness_macro_wape | 2026-10-08..2026-11-16 | macro_wape_diff (xgb_pooled - seasonal_naive) | ratio | 40 | 1000 | 42 | -0.023 | -0.0311 | -0.015 |
| order_cost_0.6x | 2026-10-08..2026-11-16 | total_cost_diff_inr (smartstock_per_item_z - last_week_avg_baseline @ 0.6x) | INR | 40 | 1000 | 42 | -17875.65 | -27099.34 | -9518.89 |
| order_cost_1.5x | 2026-10-08..2026-11-16 | total_cost_diff_inr (smartstock_per_item_z - last_week_avg_baseline @ 1.5x) | INR | 40 | 1000 | 42 | -4966.64 | -15934.73 | 4251.41 |

## 9. Limitations

- **Synthetic data:** All 200 days of consumption, delivery, closing, and waste quantities are generated synthetically (`SEED=42`); only historical weather and Indian holiday schedules are real observations.
- **Same-generator robustness test:** The `seed=7` robustness restaurant shifts existing generator multipliers by `±20%` rather than testing structural drift from an independent real-world kitchen.
- **40-day test window:** Held-out accuracy, order simulations, sensitivity, and robustness are measured over a single 40-day horizon (`2026-10-08` → `2026-11-16`), leaving day-level INR cost differences with relatively wide bootstrap intervals.
- **Non-comparable seasonal windows in cold-start:** The `14`-, `30`-, and `60`-day cold-start evaluations cover consecutive post-onboarding 40-day periods (`2026-05-15..2026-06-23`, `2026-05-31..2026-07-09`, `2026-06-30..2026-08-08`), so comparisons must be made **within** each row rather than across rows.
- **`z = 0` sits at the grid boundary:** The service-level sweep is bounded below at `z = 0.0` (no negative safety-factor shading), which is repeatedly selected for 1-day perishables (`Chicken`, `Mutton`, `Fish` at `0.6x`).
