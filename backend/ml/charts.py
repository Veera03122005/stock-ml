"""300 dpi paper charts generated via matplotlib (Agg backend)."""

from pathlib import Path
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

DPI = 300


def _style():
    plt.rcParams.update(
        {
            "font.size": 9,
            "axes.titlesize": 11,
            "axes.labelsize": 9,
            "axes.grid": True,
            "grid.alpha": 0.25,
            "figure.dpi": DPI,
        }
    )


def plot_actual_vs_predicted_chicken(test_preds_df: pd.DataFrame, out_dir: Path) -> Path:
    _style()
    sub = test_preds_df[test_preds_df["item_name"] == "Chicken"].sort_values("entry_date")
    fig, ax = plt.subplots(figsize=(8.5, 4.0))
    dates = pd.to_datetime(sub["entry_date"])
    ax.plot(dates, sub["actual_consumption"], label="Actual", color="#0f172a", linewidth=2.0)
    ax.plot(dates, sub["xgb_pooled"], label="Pooled XGBoost", color="#059669", linewidth=1.8)
    ax.plot(dates, sub["ma7"], label="7-day Moving Avg", color="#0284c7", linestyle="--", linewidth=1.4)
    ax.set_title("Chicken Daily Consumption: Actual vs Predicted (40-Day Test Window)")
    ax.set_xlabel("Date")
    ax.set_ylabel("Consumption (kg)")
    ax.legend(frameon=False)
    fig.autofmt_xdate()
    fig.tight_layout()
    out_path = out_dir / "actual_vs_predicted_chicken.png"
    fig.savefig(out_path, dpi=DPI)
    plt.close(fig)
    return out_path


def plot_wape_by_model(forecast_df: pd.DataFrame, out_dir: Path) -> Path:
    _style()
    items_only = forecast_df[~forecast_df["item"].isin(["MACRO_AVG", "INR_WEIGHTED", "ALL"])]
    pivot = items_only.pivot(index="item", columns="model", values="wape")
    order = [c for c in ["naive", "seasonal_naive", "ma7", "xgb_pooled"] if c in pivot.columns]
    pivot = pivot[order]

    fig, ax = plt.subplots(figsize=(9.0, 4.3))
    x = np.arange(len(pivot.index))
    width = 0.2
    colors = {"naive": "#94a3b8", "seasonal_naive": "#64748b", "ma7": "#0284c7", "xgb_pooled": "#059669"}
    for idx, col in enumerate(order):
        ax.bar(x + (idx - 1.5) * width, pivot[col].to_numpy() * 100.0, width, label=col, color=colors.get(col))

    ax.set_xticks(x)
    ax.set_xticklabels(pivot.index, rotation=20, ha="right")
    ax.set_ylabel("WAPE (%)")
    ax.set_title("Consumption Forecast WAPE by Model Across Items (Lower is Better)")
    ax.legend(frameon=False, ncol=4)
    fig.tight_layout()
    out_path = out_dir / "wape_by_model.png"
    fig.savefig(out_path, dpi=DPI)
    plt.close(fig)
    return out_path


def plot_cold_start_curve(cold_df: pd.DataFrame, out_dir: Path) -> Path:
    _style()
    fig, ax = plt.subplots(figsize=(7.2, 4.1))
    for model_name, color, marker in [
        ("seasonal_naive", "#64748b", "^"),
        ("ma7", "#0284c7", "s"),
        ("xgb_pooled", "#059669", "o"),
    ]:
        sub = cold_df[cold_df["model"] == model_name].sort_values("history_days")
        if sub.empty:
            continue
        ax.plot(
            sub["history_days"],
            sub["inr_weighted_wape"] * 100.0,
            marker=marker,
            linewidth=2.0,
            label=model_name,
            color=color,
        )
    ax.set_xticks([14, 30, 60])
    ax.set_xlabel("New Restaurant History Length (days, seed=7 shifted regime)")
    ax.set_ylabel("INR-Weighted WAPE (%)")
    ax.set_title("Cold-Start Transfer (Seed-7 Restaurant): Pooled XGBoost vs Baselines")
    ax.legend(frameon=False)
    fig.tight_layout()
    out_path = out_dir / "cold_start_curve.png"
    fig.savefig(out_path, dpi=DPI)
    plt.close(fig)
    return out_path


def plot_waste_predicted_vs_actual(waste_preds_df: pd.DataFrame, out_dir: Path) -> Path:
    _style()
    sub = waste_preds_df[waste_preds_df["item_name"] == "Chicken"].sort_values("entry_date")
    fig, ax = plt.subplots(figsize=(8.5, 4.0))
    dates = pd.to_datetime(sub["entry_date"])
    ax.plot(dates, sub["actual_waste"], label="Actual Waste", color="#b45309", linewidth=2.0)
    ax.plot(dates, sub["xgb_pooled"], label="Predicted Waste (xgb_pooled)", color="#059669", linewidth=1.8)
    ax.plot(dates, sub["ma7"], label="7-day Mean Waste", color="#64748b", linestyle="--", linewidth=1.3)
    ax.set_title("Chicken Daily Waste: Predicted vs Actual (40-Day Test Window)")
    ax.set_xlabel("Date")
    ax.set_ylabel("Waste (kg)")
    ax.legend(frameon=False)
    fig.autofmt_xdate()
    fig.tight_layout()
    out_path = out_dir / "waste_predicted_vs_actual.png"
    fig.savefig(out_path, dpi=DPI)
    plt.close(fig)
    return out_path


def plot_waste_vs_stockouts_by_policy(order_sim_df: pd.DataFrame, out_dir: Path) -> Path:
    _style()
    agg = order_sim_df[order_sim_df["item"] == "TOTAL_INR"].copy()
    policies = agg["policy"].tolist()

    fig, axes = plt.subplots(1, 2, figsize=(9.5, 4.2))
    x = np.arange(len(policies))

    axes[0].bar(x, agg["waste_cost"], width=0.4, label="Waste Cost (INR)", color="#d97706")
    axes[0].bar(x, agg["stockout_cost"], width=0.4, bottom=agg["waste_cost"], label="Stockout Cost (INR)", color="#dc2626")
    axes[0].set_xticks(x)
    axes[0].set_xticklabels(policies, rotation=15, ha="right", fontsize=8)
    axes[0].set_title("Total Cost Breakdown (40-Day Test)")
    axes[0].set_ylabel("INR")
    axes[0].legend(frameon=False)

    axes[1].bar(x, agg["stockout_days"], width=0.45, color="#0284c7")
    axes[1].set_xticks(x)
    axes[1].set_xticklabels(policies, rotation=15, ha="right", fontsize=8)
    axes[1].set_title("Total Stockout Item-Days (40-Day Test)")
    axes[1].set_ylabel("Stockout Item-Days")

    fig.suptitle("Order Policy Simulation: SmartStock vs Last Week's Average (INR)", y=1.02)
    fig.tight_layout()
    out_path = out_dir / "waste_vs_stockouts_by_policy.png"
    fig.savefig(out_path, dpi=DPI, bbox_inches="tight")
    plt.close(fig)
    return out_path


def plot_order_tradeoff(tradeoff_df: pd.DataFrame, out_dir: Path) -> Path:
    _style()
    sweep = tradeoff_df[tradeoff_df["policy"] == "smartstock_sweep"].sort_values("z")
    base = tradeoff_df[tradeoff_df["policy"] == "last_week_avg_baseline"].iloc[0]

    fig, ax = plt.subplots(figsize=(7.8, 4.4))
    ax.plot(
        sweep["test_waste_cost"],
        sweep["test_short_qty"],
        marker="o",
        linewidth=2.0,
        color="#059669",
        label="SmartStock (z sweep)",
    )
    for _, row in sweep.iterrows():
        label = f"z={row['z']}" + (" *" if row["selected_on_val"] else "")
        ax.annotate(
            label,
            (row["test_waste_cost"], row["test_short_qty"]),
            textcoords="offset points",
            xytext=(5, 5),
            fontsize=8,
        )

    ax.scatter(
        [base["test_waste_cost"]],
        [base["test_short_qty"]],
        color="#dc2626",
        marker="X",
        s=110,
        zorder=5,
        label="Baseline (last week's avg)",
    )
    ax.set_title("Service-Level Tradeoff: Total Waste Cost (INR) vs Stockout Units (40-Day Test)")
    ax.set_xlabel("Total Waste Cost (INR)")
    ax.set_ylabel("Total Stockout Units (mixed units)")
    ax.legend(frameon=False)
    fig.tight_layout()
    out_path = out_dir / "order_tradeoff.png"
    fig.savefig(out_path, dpi=DPI)
    plt.close(fig)
    return out_path


def plot_order_sensitivity(sens_df: pd.DataFrame, out_dir: Path) -> Path:
    _style()
    fig, ax = plt.subplots(figsize=(8.0, 4.4))
    styles = [
        ("smartstock_global_z", "SmartStock (val-opt global z)", "#059669", "o", "-"),
        ("smartstock_per_item_z", "SmartStock (val-opt per-item z)", "#0284c7", "d", "-"),
        ("smartstock_heuristic_z", "SmartStock (heuristic z=0.84/1.28)", "#d97706", "s", "--"),
        ("last_week_avg_baseline", "Baseline (last week's avg)", "#dc2626", "X", ":"),
    ]
    for policy, label, color, marker, ls in styles:
        sub = sens_df[sens_df["policy"] == policy].sort_values("margin_multiplier")
        if sub.empty:
            continue
        ax.plot(
            sub["margin_multiplier"],
            sub["test_total_cost"],
            marker=marker,
            linestyle=ls,
            linewidth=2.0,
            color=color,
            label=label,
        )
    ax.set_xticks([0.6, 1.0, 1.5, 2.0, 2.5])
    ax.set_xlabel("Stockout Lost-Margin Multiplier (x cost_per_unit)")
    ax.set_ylabel("40-Day Test Total Cost (INR)")
    ax.set_title("Margin Sensitivity: Total Cost vs Stockout Margin Multiplier")
    ax.legend(frameon=False)
    fig.tight_layout()
    out_path = out_dir / "order_sensitivity.png"
    fig.savefig(out_path, dpi=DPI)
    plt.close(fig)
    return out_path


def plot_feature_importance(cons_model, feature_names: list[str], out_dir: Path) -> Path:
    _style()
    importances = np.asarray(cons_model.feature_importances_, dtype=float)
    order = np.argsort(importances)
    sorted_names = [feature_names[i] for i in order]
    sorted_vals = importances[order]

    fig, ax = plt.subplots(figsize=(7.5, 4.5))
    ax.barh(sorted_names, sorted_vals, color="#059669")
    ax.set_xlabel("XGBoost Gain/Split Importance")
    ax.set_title("Pooled Consumption Model Feature Importance")
    fig.tight_layout()
    out_path = out_dir / "feature_importance.png"
    fig.savefig(out_path, dpi=DPI)
    plt.close(fig)
    return out_path
