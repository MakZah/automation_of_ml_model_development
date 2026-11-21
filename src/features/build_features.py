from sklearn.base import BaseEstimator, TransformerMixin


class CreditFeatures(BaseEstimator, TransformerMixin):
    """Агрегаты считаются одинаково при обучении и инференсе."""

    def fit(self, X, y=None):
        return self

    def transform(self, X):
        result = X.copy()
        result["mean_bill"] = result[[f"BILL_AMT{i}" for i in range(1, 7)]].mean(axis=1)
        result["mean_payment"] = result[[f"PAY_AMT{i}" for i in range(1, 7)]].mean(axis=1)
        result["max_delay"] = result[["PAY_0"] + [f"PAY_{i}" for i in range(2, 7)]].max(axis=1)
        return result
