"""ML 1: crop recommendation (soil + climate fit).

Data:   data/raw/crop_recommendation.csv (real public dataset)
Model:  Random Forest classifier
Input:  N, P, K, temperature, humidity, ph, rainfall
Output: probability that each crop suits these conditions

Only the field crops listed in data/tables/crops.csv are kept (fruit crops
like mango or apple are not part of fertiliser distribution here).
"""

import json
import pathlib

import joblib
import pandas as pd
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import accuracy_score
from sklearn.model_selection import cross_val_score, train_test_split

ROOT = pathlib.Path(__file__).resolve().parent.parent
SAVED = ROOT / "ml" / "saved"
FEATURES = ["N", "P", "K", "temperature", "humidity", "ph", "rainfall"]


def load_data():
    df = pd.read_csv(ROOT / "data" / "raw" / "crop_recommendation.csv")
    crops = pd.read_csv(ROOT / "data" / "tables" / "crops.csv")["crop"]
    return df[df["label"].isin(crops)].reset_index(drop=True)


def main():
    df = load_data()
    X, y = df[FEATURES], df["label"]
    X_tr, X_te, y_tr, y_te = train_test_split(X, y, test_size=0.2, stratify=y, random_state=42)

    model = RandomForestClassifier(n_estimators=300, min_samples_leaf=2, random_state=42)
    model.fit(X_tr, y_tr)
    test_acc = accuracy_score(y_te, model.predict(X_te))
    cv_acc = cross_val_score(
        RandomForestClassifier(n_estimators=300, min_samples_leaf=2, random_state=42),
        X, y, cv=5).mean()

    # Majority-class baseline: what accuracy you get by always guessing one crop
    baseline = y_te.value_counts(normalize=True).max()

    SAVED.mkdir(parents=True, exist_ok=True)
    joblib.dump(model, SAVED / "crop_model.pkl")
    metrics = {
        "rows": len(df), "crops": sorted(y.unique().tolist()),
        "test_accuracy": round(test_acc, 4), "cv5_accuracy": round(cv_acc, 4),
        "majority_baseline_accuracy": round(baseline, 4),
        "feature_importance": dict(zip(FEATURES, model.feature_importances_.round(3).tolist())),
    }
    (SAVED / "metrics_crop.json").write_text(json.dumps(metrics, indent=2))
    print(f"[crop]  test accuracy {test_acc:.3f} | 5-fold CV {cv_acc:.3f} | baseline {baseline:.3f}")


if __name__ == "__main__":
    main()
