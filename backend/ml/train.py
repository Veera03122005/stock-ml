"""Train pooled XGBoost consumption and waste models on the 140/20/40 demo split."""

from datetime import timedelta
import json
from pathlib import Path
import joblib
import numpy as np
from xgboost import XGBRegressor

from backend.config import Config
from backend.db import SessionLocal
from backend.ml.features import (
    CONSUMPTION_FEATURES,
    WASTE_FEATURES,
    build_training_dataset,
)
from backend.models import DailyEntry, Item, Restaurant
from backend.seed.demo import DEMO_START_DATE

TRAIN_DAYS = 140
VAL_DAYS = 20
TEST_DAYS = 40


def get_split_dates(start_date=DEMO_START_DATE) -> dict:
    train_end = start_date + timedelta(days=TRAIN_DAYS - 1)
    val_start = train_end + timedelta(days=1)
    val_end = val_start + timedelta(days=VAL_DAYS - 1)
    test_start = val_end + timedelta(days=1)
    test_end = test_start + timedelta(days=TEST_DAYS - 1)
    return {
        "train_start": start_date,
        "train_end": train_end,
        "val_start": val_start,
        "val_end": val_end,
        "test_start": test_start,
        "test_end": test_end,
    }


def _make_xgb() -> XGBRegressor:
    return XGBRegressor(
        n_estimators=300,
        max_depth=4,
        learning_rate=0.05,
        subsample=0.9,
        colsample_bytree=0.9,
        random_state=Config.SEED,
        n_jobs=1,
        early_stopping_rounds=25,
        eval_metric="mae",
    )


def train_pooled_models(models_dir: Path | None = None) -> dict:
    """Train pooled consumption & waste XGBoost models strictly on train+val (no test leakage)."""
    out_dir = models_dir or Config.MODELS_DIR
    out_dir.mkdir(parents=True, exist_ok=True)

    db = SessionLocal()
    try:
        restaurant = (
            db.query(Restaurant)
            .filter(Restaurant.name == "Demo Non-Veg Kitchen")
            .first()
        )
        if not restaurant:
            raise RuntimeError("Demo Non-Veg Kitchen not found in DB. Run demo seed first.")

        items = (
            db.query(Item)
            .filter(Item.restaurant_id == restaurant.id, Item.is_active.is_(True))
            .order_by(Item.id.asc())
            .all()
        )
        entries_by_item: dict[int, list] = {}
        for it in items:
            entries_by_item[it.id] = (
                db.query(DailyEntry)
                .filter(
                    DailyEntry.restaurant_id == restaurant.id,
                    DailyEntry.item_id == it.id,
                )
                .order_by(DailyEntry.entry_date.asc())
                .all()
            )

        df = build_training_dataset(db, restaurant, items, entries_by_item, min_history_days=14)
        splits = get_split_dates(DEMO_START_DATE)

        train_df = df[df["entry_date"] <= splits["train_end"]].copy()
        val_df = df[
            (df["entry_date"] >= splits["val_start"])
            & (df["entry_date"] <= splits["val_end"])
        ].copy()
        test_df = df[df["entry_date"] >= splits["test_start"]].copy()

        if train_df.empty or val_df.empty:
            raise RuntimeError("Insufficient rows in train or val split.")

        # 1. Train pooled consumption XGBoost on train (early-stop on val)
        X_train_c = train_df[CONSUMPTION_FEATURES]
        y_train_c = train_df["target_cons_norm"]
        X_val_c = val_df[CONSUMPTION_FEATURES]
        y_val_c = val_df["target_cons_norm"]

        cons_model = _make_xgb()
        cons_model.fit(
            X_train_c,
            y_train_c,
            eval_set=[(X_val_c, y_val_c)],
            verbose=False,
        )

        # Populate causal predicted consumption ratio for waste model training
        train_pred_cons = np.maximum(0.0, cons_model.predict(X_train_c) * train_df["scale"].to_numpy())
        val_pred_cons = np.maximum(0.0, cons_model.predict(X_val_c) * val_df["scale"].to_numpy())
        train_df["pred_cons_over_opening"] = train_pred_cons / train_df["expected_open"].to_numpy()
        val_df["pred_cons_over_opening"] = val_pred_cons / val_df["expected_open"].to_numpy()

        # 2. Train pooled waste XGBoost on train (early-stop on val)
        X_train_w = train_df[WASTE_FEATURES]
        y_train_w = train_df["target_waste_norm"]
        X_val_w = val_df[WASTE_FEATURES]
        y_val_w = val_df["target_waste_norm"]

        waste_model = _make_xgb()
        waste_model.fit(
            X_train_w,
            y_train_w,
            eval_set=[(X_val_w, y_val_w)],
            verbose=False,
        )

        joblib.dump(cons_model, out_dir / "consumption_xgb.joblib")
        joblib.dump(waste_model, out_dir / "waste_xgb.joblib")

        val_cons_mae = float(
            np.mean(np.abs(val_pred_cons - val_df["actual_consumption"].to_numpy()))
        )
        val_pred_waste = np.maximum(0.0, waste_model.predict(X_val_w) * val_df["scale"].to_numpy())
        val_waste_mae = float(
            np.mean(np.abs(val_pred_waste - val_df["actual_waste"].to_numpy()))
        )

        meta = {
            "seed": Config.SEED,
            "consumption_features": CONSUMPTION_FEATURES,
            "waste_features": WASTE_FEATURES,
            "splits": {k: v.isoformat() for k, v in splits.items()},
            "rows": {
                "train": int(len(train_df)),
                "val": int(len(val_df)),
                "test": int(len(test_df)),
            },
            "val_consumption_mae": round(val_cons_mae, 4),
            "val_waste_mae": round(val_waste_mae, 4),
        }
        (out_dir / "metadata.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
        return meta
    finally:
        db.close()


if __name__ == "__main__":
    info = train_pooled_models()
    print("Training complete:", info)
