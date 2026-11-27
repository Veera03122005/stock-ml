"""Waste prediction inference helper using pooled XGBoost or ma7 fallback."""

from pathlib import Path
import joblib
import pandas as pd

from backend.config import Config
from backend.ml.features import WASTE_FEATURES

_WASTE_MODEL_CACHE = None


def load_waste_model(models_dir: Path | None = None):
    global _WASTE_MODEL_CACHE
    path = (models_dir or Config.MODELS_DIR) / "waste_xgb.joblib"
    if not path.is_file():
        return None
    if _WASTE_MODEL_CACHE is None:
        _WASTE_MODEL_CACHE = joblib.load(path)
    return _WASTE_MODEL_CACHE


def predict_waste_for_item(
    approved_days: int,
    history_df: pd.DataFrame,
    waste_base_features: dict,
    predicted_consumption: float,
    scale: float,
    latest_closing: float,
    models_dir: Path | None = None,
) -> tuple[float | None, str]:
    """Return (predicted_waste, model_badge) applying Section 4.1/4.2 history rules."""
    if approved_days < 7 or history_df.empty:
        return None, "none"

    if approved_days < 14:
        tail = history_df.tail(7)
        val = round(max(0.0, float(tail["wasted"].mean())), 2)
        return val, "ma7"

    model = load_waste_model(models_dir)
    if model is None:
        tail = history_df.tail(7)
        val = round(max(0.0, float(tail["wasted"].mean())), 2)
        return val, "ma7"

    row = dict(waste_base_features)
    row["pred_cons_over_opening"] = float(predicted_consumption) / max(float(latest_closing), 1.0)
    X = pd.DataFrame([row])[WASTE_FEATURES]
    pred_ratio = float(model.predict(X)[0])
    val = round(max(0.0, pred_ratio * scale), 2)
    return val, "xgb_pooled"
