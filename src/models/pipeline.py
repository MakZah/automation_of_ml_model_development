from sklearn.compose import ColumnTransformer
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler
from src.features.build_features import CreditFeatures

CATEGORICAL = ["SEX", "EDUCATION", "MARRIAGE"]
NUMERIC = (
    ["LIMIT_BAL", "AGE", "PAY_0"]
    + [f"PAY_{i}" for i in range(2, 7)]
    + [f"{prefix}{i}" for prefix in ("BILL_AMT", "PAY_AMT") for i in range(1, 7)]
    + ["mean_bill", "mean_payment", "max_delay"]
)


def create_pipeline():
    numeric = Pipeline(
        [("imputer", SimpleImputer(strategy="median")), ("scaler", StandardScaler())]
    )
    categorical = Pipeline(
        [
            ("imputer", SimpleImputer(strategy="most_frequent")),
            ("onehot", OneHotEncoder(handle_unknown="ignore")),
        ]
    )
    return Pipeline(
        [
            ("features", CreditFeatures()),
            (
                "preprocessor",
                ColumnTransformer([("num", numeric, NUMERIC), ("cat", categorical, CATEGORICAL)]),
            ),
            ("classifier", LogisticRegression(max_iter=1000, random_state=42)),
        ]
    )
