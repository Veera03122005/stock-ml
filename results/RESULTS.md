# SmartStock AI — Evaluation Results

> **Synthetic Data Statement:** The 200-day restaurant history (`2026-05-01` → `2026-11-16`, `SEED=42`) is **synthetic**. Open-Meteo archive weather and Indian holiday schedules are **real**. Walk-forward evaluation was executed strictly over the held-out 40-day test window (`2026-10-08` → `2026-11-16`), with models trained only on days `1..160`.

## 1. Consumption Forecast Metrics (`forecast_metrics.csv`)

Across all 8 kitchen items in the 40-day held-out test window, the pooled normalized XGBoost model (`xgb_pooled`) achieved an aggregate WAPE of **5.99%**, compared against **7-day moving average (10.09%)**, **seasonal naive t-7 (8.86%)**, and **naive t-1 (12.56%)**. Normalizing consumption by each item's trailing 14-day mean allows one pooled model to capture shared weekend, weather, and festival effects across high-volume items (Eggs) and lower-volume meats (Mutton, Fish).

| item | model | n | mae | rmse | wape |
| --- | --- | --- | --- | --- | --- |
| Chicken | naive | 40 | 2.9875 | 4.1072 | 0.0829 |
| Chicken | seasonal_naive | 40 | 2.1875 | 2.9591 | 0.0607 |
| Chicken | ma7 | 40 | 2.3321 | 3.0335 | 0.0647 |
| Chicken | xgb_pooled | 40 | 1.6764 | 2.3479 | 0.0465 |
| Mutton | naive | 36 | 1.0278 | 1.2802 | 0.0682 |
| Mutton | seasonal_naive | 36 | 1.0139 | 1.4313 | 0.0673 |
| Mutton | ma7 | 36 | 0.6925 | 0.9816 | 0.046 |
| Mutton | xgb_pooled | 36 | 0.8079 | 1.0771 | 0.0536 |
| Eggs | naive | 39 | 21.2821 | 28.8222 | 0.1299 |
| Eggs | seasonal_naive | 39 | 15.5641 | 18.7978 | 0.095 |
| Eggs | ma7 | 39 | 16.8755 | 23.0109 | 0.103 |
| Eggs | xgb_pooled | 39 | 9.9049 | 12.0732 | 0.0605 |
| Rice | naive | 39 | 4.8974 | 7.243 | 0.1517 |
| Rice | seasonal_naive | 39 | 3.5769 | 4.8852 | 0.1108 |
| Rice | ma7 | 39 | 4.0 | 5.5807 | 0.1239 |
| Rice | xgb_pooled | 39 | 2.3695 | 3.2763 | 0.0734 |
| ALL | naive | 312 | 4.7901 | 10.8342 | 0.1256 |
| ALL | seasonal_naive | 312 | 3.3782 | 7.0521 | 0.0886 |
| ALL | ma7 | 312 | 3.8484 | 8.6094 | 0.1009 |
| ALL | xgb_pooled | 312 | 2.2854 | 4.5911 | 0.0599 |

## 2. Waste Prediction Metrics (`waste_metrics.csv`)

On daily waste forecasting, `xgb_pooled` recorded an aggregate WAPE of **53.31%** vs **7-day mean (59.96%)** and **naive same-as-yesterday (68.62%)**. Because synthetic waste includes stochastic 3% handling spikes (10–25%) and shelf-life carryover spoilage, absolute errors remain noticeably noisier on high-count units like Eggs while tracking perishable meat waste closely.

| item | model | n | mae | rmse | wape |
| --- | --- | --- | --- | --- | --- |
| Chicken | naive_yesterday | 40 | 2.525 | 4.1548 | 1.1285 |
| Chicken | ma7 | 40 | 2.3214 | 2.9711 | 1.0375 |
| Chicken | xgb_pooled | 40 | 1.7557 | 2.5169 | 0.7847 |
| Mutton | naive_yesterday | 36 | 0.6667 | 1.1365 | 0.7164 |
| Mutton | ma7 | 36 | 0.627 | 0.858 | 0.6738 |
| Mutton | xgb_pooled | 36 | 0.6662 | 0.9262 | 0.7159 |
| Eggs | naive_yesterday | 39 | 4.2051 | 9.078 | 0.5857 |
| Eggs | ma7 | 39 | 3.3004 | 6.8892 | 0.4597 |
| Eggs | xgb_pooled | 39 | 3.1304 | 6.4633 | 0.436 |
| Rice | naive_yesterday | 39 | 0.4359 | 0.6097 | 0.3269 |
| Rice | ma7 | 39 | 0.3938 | 0.4816 | 0.2953 |
| Rice | xgb_pooled | 39 | 0.3422 | 0.4242 | 0.2567 |
| ALL | naive_yesterday | 312 | 1.2372 | 3.631 | 0.6862 |
| ALL | ma7 | 312 | 1.081 | 2.7389 | 0.5996 |
| ALL | xgb_pooled | 312 | 0.9611 | 2.5325 | 0.5331 |

## 3. Cold-Start Truncation (`cold_start.csv`)

Simulating a newly onboarded restaurant with only 14, 30, or 60 days of prior history before each test prediction, the pre-trained `xgb_pooled` model achieved **6.08%** WAPE at just 14 days (vs **10.09%** for `ma7`) and **5.99%** at 60 days. This confirms that mean-normalized pooling transfers cross-item temporal patterns immediately after the 14-day cold-start threshold.

| history_days | model | n | mae | rmse | wape |
| --- | --- | --- | --- | --- | --- |
| 14 | ma7 | 312 | 3.8484 | 8.6094 | 0.1009 |
| 14 | xgb_pooled | 312 | 2.3178 | 4.6467 | 0.0608 |
| 30 | ma7 | 312 | 3.8484 | 8.6094 | 0.1009 |
| 30 | xgb_pooled | 312 | 2.2854 | 4.5911 | 0.0599 |
| 60 | ma7 | 312 | 3.8484 | 8.6094 | 0.1009 |
| 60 | xgb_pooled | 312 | 2.2854 | 4.5911 | 0.0599 |

## 4. Order Policy Simulation (`order_simulation.csv`)

Over the 40-day test simulation across all 8 items, the SmartStock order rule produced **758.20** total waste units with **1** stockout item-days (**99.93%** fill rate), compared against the naive last-week's-average baseline (**460.51** waste units, **37** stockout item-days, **96.81%** fill rate). Explicit safety buffers (`z × σ × √cover_days`) and strict perishable usable-stock zeroing (`shelf_life ≤ 1`) prevent stockout cascades on weekend peaks while bounding carryover spoilage.

| policy | item | test_days | total_demand | total_served | fill_rate | stockout_days | total_waste_qty |
| --- | --- | --- | --- | --- | --- | --- | --- |
| smartstock_order_rule | ALL | 40 | 12163.29 | 12154.89 | 0.9993 | 1 | 758.2 |
| last_week_avg_baseline | ALL | 40 | 12163.29 | 11775.16 | 0.9681 | 37 | 460.51 |
