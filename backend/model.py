import pandas as pd
import numpy as np
import os
import pickle

from sklearn.impute import KNNImputer
from sklearn.model_selection import train_test_split, StratifiedKFold, cross_val_score
from sklearn.ensemble import ExtraTreesClassifier, StackingClassifier
from lightgbm import LGBMClassifier
from catboost import CatBoostClassifier
from sklearn.preprocessing import StandardScaler
from sklearn.pipeline import Pipeline
from imblearn.combine import SMOTEENN
from sklearn.metrics import accuracy_score, precision_score, recall_score, f1_score, confusion_matrix
from xgboost import XGBClassifier

# ===================== Feature Engineering Function =====================
def preprocess_dataset(path="dataset/diabetes.csv"):
    # Load dataset
    df = pd.read_csv(path)

    # Replace zeros with NaN for medical columns
    cols_to_replace = ['Glucose', 'BloodPressure', 'SkinThickness', 'Insulin', 'BMI']
    df[cols_to_replace] = df[cols_to_replace].replace(0, np.nan)

    # Impute missing values
    imputer = KNNImputer(n_neighbors=5)
    df_imputed = pd.DataFrame(imputer.fit_transform(df), columns=df.columns)

    # -------- Feature Engineering --------
    df_imputed["AgeGroup"] = pd.cut(df_imputed["Age"], bins=[20, 30, 50, 100], labels=[0, 1, 2])
    df_imputed["BMI_Age"] = df_imputed["BMI"] * df_imputed["Age"]
    df_imputed["Glucose_BMI"] = df_imputed["Glucose"] / (df_imputed["BMI"] + 1)
    df_imputed["Insulin_Glucose"] = df_imputed["Insulin"] / (df_imputed["Glucose"] + 1)

    # Normalize by medical ranges (risk features)
    df_imputed["Glucose_Risk"] = (df_imputed["Glucose"] > 120).astype(int)
    df_imputed["BMI_Risk"] = (df_imputed["BMI"] > 25).astype(int)

    # -------- Outlier Handling --------
    for col in ["Glucose", "BloodPressure", "SkinThickness", "Insulin", "BMI"]:
        q1 = df_imputed[col].quantile(0.01)
        q3 = df_imputed[col].quantile(0.99)
        df_imputed[col] = np.clip(df_imputed[col], q1, q3)

    return df_imputed


# ===================== Training Function =====================
def train_models():
    df_imputed = preprocess_dataset()

    X = df_imputed.drop("Outcome", axis=1)
    y = df_imputed["Outcome"]

    # Apply SMOTEENN for balancing + noise reduction
    smoteenn = SMOTEENN(random_state=42)
    X, y = smoteenn.fit_resample(X, y)

    # Train-test split
    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=0.2, random_state=42, stratify=y
    )

    # Define models with pipelines (scaling included)
    models = {
        "Extra Trees": Pipeline([
            ("scaler", StandardScaler()),
            ("clf", ExtraTreesClassifier(n_estimators=300, max_depth=None, random_state=42))
        ]),
        "LightGBM": Pipeline([
            ("scaler", StandardScaler()),
            ("clf", LGBMClassifier(n_estimators=300, learning_rate=0.05, max_depth=-1, num_leaves=50, random_state=42))
        ]),
        "CatBoost": Pipeline([
            ("scaler", StandardScaler()),
            ("clf", CatBoostClassifier(iterations=300, learning_rate=0.05, depth=6, verbose=0, random_state=42))
        ]),
        "XGBoost": Pipeline([
            ("scaler", StandardScaler()),
            ("clf", XGBClassifier(n_estimators=300, learning_rate=0.05, max_depth=6, use_label_encoder=False, eval_metric="logloss", random_state=42))
        ])
    }

    # Stacking classifier
    stacking = StackingClassifier(
        estimators=[(name.lower().replace(" ", "_"), model) for name, model in models.items()],
        final_estimator=LGBMClassifier(random_state=42),
        stack_method='predict_proba',
        n_jobs=-1
    )
    models["Stacking"] = stacking

    # Ensure models folder exists
    os.makedirs("models", exist_ok=True)

    # Train, evaluate, and save each model
    for name, model in models.items():
        print(f"\n🔹 Training {name}...")
        model.fit(X_train, y_train)

        # Predictions
        y_pred = model.predict(X_test)

        # Evaluation
        acc = accuracy_score(y_test, y_pred)
        prec = precision_score(y_test, y_pred)
        rec = recall_score(y_test, y_pred)
        f1 = f1_score(y_test, y_pred)
        cm = confusion_matrix(y_test, y_pred)

        print(f"{name} Results:")
        print(f"Accuracy:  {acc:.4f}")
        print(f"Precision: {prec:.4f}")
        print(f"Recall:    {rec:.4f}")
        print(f"F1 Score:  {f1:.4f}")
        print("Confusion Matrix:")
        print(cm)

        # Cross-validation score
        cv = StratifiedKFold(n_splits=5, shuffle=True, random_state=42)
        cv_scores = cross_val_score(model, X, y, cv=cv, scoring="accuracy")
        print(f"Cross-Validation Accuracy: {cv_scores.mean():.4f} (+/- {cv_scores.std():.4f})")

        # Save model
        with open(f"models/{name.lower().replace(' ', '_')}.pkl", "wb") as f:
            pickle.dump(model, f)
        print(f"✅ {name} model saved!")

# ===================== Load Model Function =====================
def load_model(model_name):
    with open(f"models/{model_name.lower().replace(' ', '_')}.pkl", "rb") as f:
        return pickle.load(f)

# ===================== Run =====================
if __name__ == "__main__":
    train_models()
