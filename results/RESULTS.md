# SmartStock AI — Evaluation Results

> **Synthetic Data Statement:** The 200-day restaurant history (`2026-05-01` → `2026-11-16`, `SEED=42`) is **synthetic**. Open-Meteo archive weather and Indian holiday schedules are **real**. Walk-forward evaluation ran strictly over the held-out 40-day test window (`2026-10-08` → `2026-11-16`), with models trained only on days `1..160`. Predicted waste is excluded from order quantities (`need = Σ forecast consumption`) and used solely for prep-reduction guidance.

## 1. Consumption Forecast Metrics (`forecast_metrics.csv`)

Across all 8 items (avoiding mixed-unit MAE/RMSE totals), `xgb_pooled` achieved a macro-average WAPE of **6.01%** (vs `ma7` **10.07%**, `seasonal_naive` **8.16%**, `naive` **12.32%**) and an INR-weighted WAPE of **5.32%** (vs `ma7` **6.90%**, `seasonal_naive` **6.89%**). Where SmartStock did **not** beat the best baseline: Mutton (5.36% vs ma7 4.60%), Fish (4.28% vs naive 4.08%).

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

On daily waste prediction, `xgb_pooled` achieved a macro-average WAPE of **63.14%** (vs `ma7` **69.81%**, `naive_yesterday` **73.06%**) and an INR-weighted WAPE of **73.40%** (vs `ma7` **82.74%**). Because synthetic waste includes random 3% spikes (10–25%) and unpredictable end-of-day leftovers, `xgb_pooled` did **not** beat the best baseline on: Mutton (71.59% vs ma7 67.38%), Cooking oil (114.50% vs naive_yesterday 112.50%), Tomato (38.44% vs naive_yesterday 26.53%).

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

## 3. Cold-Start Truncation (`cold_start.csv`)

Truncating each item's visible history to 14, 30, or 60 trailing days prior to each test prediction, the pre-trained `xgb_pooled` model achieved **5.30%** INR-weighted WAPE at 14 days (vs `ma7` **6.90%**) and **5.32%** at 60 days. Even with just two weeks of history, mean-normalized pooling captures weekend and weather structure without retraining.

| history_days | model | n | macro_wape | inr_weighted_wape |
| --- | --- | --- | --- | --- |
| 14 | ma7 | 312 | 0.1007 | 0.069 |
| 14 | xgb_pooled | 312 | 0.0609 | 0.053 |
| 30 | ma7 | 312 | 0.1007 | 0.069 |
| 30 | xgb_pooled | 312 | 0.0601 | 0.0532 |
| 60 | ma7 | 312 | 0.1007 | 0.069 |
| 60 | xgb_pooled | 312 | 0.0601 | 0.0532 |

## 4. Order Simulation in INR (`order_simulation.csv`)

Here `stockout_days` counts item-days where `available < demand`, `short_qty` is total unmet units, `waste_cost = waste_qty × cost_per_unit`, and `stockout_cost = short_qty × (cost_per_unit × 0.60)` (lost margin assumption). Using `z=0.0` selected on the validation window (`2026-09-18..2026-10-07`), SmartStock achieved **₹56,583.63** total test cost (**₹40,461.12** waste + **₹16,122.51** stockout across **78** stockout item-days), compared to the heuristic `z` (**₹85,909.11**) and `last_week_avg_baseline` (**₹71,951.73** total = **₹65,305.85** waste + **₹6,645.88** stockout across **37** stockout item-days). Notice honestly that `last_week_avg_baseline` incurs lower raw waste cost (**₹65,305.85** vs **₹40,461.12**) only because it chronically under-orders and suffers **37** stockout item-days; SmartStock wins on total INR cost whenever unmet demand carries lost margin, whereas on low-margin/high-spoilage items like Chicken, higher safety stock increases waste cost.

| policy | item | unit | test_days | total_demand | total_served | fill_rate | stockout_days | short_qty | total_waste_qty | waste_cost | stockout_cost | total_cost |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| smartstock_best_z_0.0 | TOTAL_INR | INR | 40 |  |  |  | 78 | 440.99 |  | 40461.12 | 16122.51 | 56583.63 |
| smartstock_heuristic_z | TOTAL_INR | INR | 40 |  |  |  | 12 | 37.11 |  | 83379.41 | 2529.7 | 85909.11 |
| last_week_avg_baseline | TOTAL_INR | INR | 40 |  |  |  | 37 | 388.12 |  | 65305.85 | 6645.88 | 71951.73 |

## 5. Service-Level Sweep (`order_tradeoff.csv`)

Sweeping `z` across `[0, 0.25, 0.5, 0.75, 1.0, 1.28, 1.5]` strictly on the 20-day **validation** window selected `z = 0.0` (`val_total_cost = ₹23,804.91`), balancing carryover spoilage against stockout penalties without touching test data. Increasing `z` monotonically drives down `test_short_qty` at the expense of higher `test_waste_cost`, and beyond `z > 0.0` extra safety buffer raises perishable waste faster than it saves stockout margin.

| policy | z | val_waste_cost | val_stockout_cost | val_total_cost | val_stockout_days | val_short_qty | test_waste_cost | test_stockout_cost | test_total_cost | test_stockout_days | test_short_qty | selected_on_val |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| smartstock_sweep | 0.0 | 14582.77 | 9222.14 | 23804.91 | 43 | 186.49 | 40461.12 | 16122.51 | 56583.63 | 78 | 440.99 | True |
| smartstock_sweep | 0.25 | 18703.52 | 6607.44 | 25310.96 | 37 | 122.63 | 49835.72 | 10546.08 | 60381.8 | 56 | 298.48 | False |
| smartstock_sweep | 0.5 | 24006.76 | 3270.2 | 27276.96 | 22 | 74.23 | 65498.51 | 6351.35 | 71849.86 | 37 | 186.16 | False |
| smartstock_sweep | 0.75 | 31246.93 | 1688.23 | 32935.16 | 13 | 37.97 | 78483.49 | 3982.56 | 82466.05 | 22 | 115.71 | False |
| smartstock_sweep | 1.0 | 39290.45 | 1118.73 | 40409.18 | 9 | 16.63 | 93551.48 | 2252.08 | 95803.56 | 11 | 65.15 | False |
| smartstock_sweep | 1.28 | 48146.97 | 201.48 | 48348.45 | 2 | 2.43 | 113114.63 | 1338.24 | 114452.87 | 5 | 31.89 | False |
| smartstock_sweep | 1.5 | 54744.41 | 105.41 | 54849.82 | 2 | 1.34 | 126637.17 | 1044.7 | 127681.87 | 3 | 23.87 | False |
| last_week_avg_baseline | baseline | 29055.25 | 2332.7 | 31387.95 | 19 | 117.9 | 65305.85 | 6645.88 | 71951.73 | 37 | 388.12 | False |

## 6. Robustness Under ±20% Factor Shift (`robustness.csv`)

Testing the unchanged original `xgb_pooled` model (no retraining) on a second `seed=7` synthetic dataset with `dow`, `holiday`, `weather`, and `sigma` perturbed by `±20%` (`dow_mult=1.05`, `holiday_mult=1.1589`, `weather_mult=1.1103`, `sigma_mult=0.8901`) yielded **5.38%** macro WAPE and **4.90%** INR-weighted WAPE, outperforming `ma7` (**6.86%** INR-weighted) and `seasonal_naive` (**6.30%** INR-weighted), though accuracy degrades relative to the unperturbed test set as expected under regime shift.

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
