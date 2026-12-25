"""Tree models to compare with the regression (Part 2).

They get the same information as the regression with event features, but find their own
combinations. Settings were chosen on Sep to Oct 2019, before looking at the test months.

Reuse in code:
    from tree_models import fit_trees, predict_trees, gradient_boosting, random_forest
"""

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier, RandomForestClassifier

INPUTS = ["line", "station", "hour", "weekday", "direction", "peak", "weather",
          "event_window", "weeknight_game", "shares_track"]


def gradient_boosting(learning_rate=0.05, trees=300, leaves=63):
    return HistGradientBoostingClassifier(
        learning_rate=learning_rate, max_iter=trees, max_leaf_nodes=leaves, min_samples_leaf=50,
        categorical_features=[c != "hour" for c in INPUTS], early_stopping=False, random_state=0)


def random_forest(smallest_leaf=5e-5, trees=200):
    """smallest_leaf is the least share of all training stops a leaf may hold."""
    return RandomForestClassifier(trees, min_weight_fraction_leaf=smallest_leaf, max_features=0.5,
                                  n_jobs=-1, random_state=0)


def _numbers(rows, categories):
    """Turn categories into code numbers. The day starts at 4 am, so 1 am counts as late night."""
    return pd.DataFrame({c: (rows[c].astype(int) - 4) % 24 if c == "hour"
                         else categories[c].get_indexer(rows[c].astype(str)) for c in INPUTS})


def fit_trees(model, train):
    """Fit on counts of identical stops, which is much faster than one row per stop."""
    categories = {c: pd.Index(sorted(train[c].astype(str).unique())) for c in INPUTS if c != "hour"}
    cells = train.groupby(INPUTS)["is_late"].agg(late="sum", stops="size").reset_index()
    x = _numbers(cells, categories)
    x, y = pd.concat([x, x]), np.r_[np.ones(len(cells)), np.zeros(len(cells))]
    weight = np.r_[cells["late"], cells["stops"] - cells["late"]]
    used = weight > 0
    return categories, model.fit(x[used], y[used], sample_weight=weight[used])


def predict_trees(fitted, rows):
    categories, model = fitted
    return model.predict_proba(_numbers(rows, categories))[:, 1]
