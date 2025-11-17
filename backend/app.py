from flask import Flask, request, jsonify
import pandas as pd
from flask_cors import CORS
import numpy as np
import os
from model import train_models, load_model  # your model.py functions
from sklearn.impute import KNNImputer
import warnings

# -----------------------------
# Suppress sklearn warnings
# -----------------------------
warnings.filterwarnings("ignore", message="X does not have valid feature names")

# Fix Loky/Joblib CPU warning on Windows
os.environ["LOKY_MAX_CPU_COUNT"] = "4"

app = Flask(__name__)
CORS(app)

# -----------------------------
# Load all models
# -----------------------------
models = {}
for model_name in ["stacking", "catboost", "extra_trees", "lightgbm", "xgboost"]:
    try:
        models[model_name] = load_model(model_name)
        print(f"✅ Model '{model_name}' loaded successfully!")
    except Exception as e:
        print(f"⚠️ Could not load '{model_name}':", e)

# Default model
current_model = models.get("stacking", None)

# -----------------------------
# Route: Upload CSV & train models
# -----------------------------
UPLOAD_FOLDER = "uploads"
os.makedirs(UPLOAD_FOLDER, exist_ok=True)
app.config["UPLOAD_FOLDER"] = UPLOAD_FOLDER

@app.route("/train", methods=["POST"])
def train():
    if "file" not in request.files:
        return jsonify({"error": "No file uploaded"}), 400

    file = request.files["file"]
    if file.filename == "":
        return jsonify({"error": "Empty filename"}), 400

    filename = file.filename
    file_path = os.path.join(app.config["UPLOAD_FOLDER"], filename)
    file.save(file_path)

    # Replace default dataset path
    os.makedirs("dataset", exist_ok=True)
    os.replace(file_path, "dataset/diabetes.csv")

    try:
        train_models()
        return jsonify({"message": "✅ Models trained successfully!"})
    except Exception as e:
        print("Training error:", e)
        return jsonify({"error": str(e)}), 500

# -----------------------------
# Route: Predict
# -----------------------------
# -----------------------------
# Route: Predict
# -----------------------------
@app.route("/predict", methods=["POST"])
def predict():
    global current_model
    if current_model is None:
        return jsonify({"error": "No model loaded"}), 500

    try:
        data = request.json

        # -----------------------------
        # 1️⃣ Map input JSON to base features
        # -----------------------------
        base_features = [
            "Pregnancies", "Glucose", "BloodPressure", "SkinThickness",
            "Insulin", "BMI", "DiabetesPedigreeFunction", "Age"
        ]
        mapped_data = {}
        for feature in base_features:
            match = next((k for k in data.keys() if k.lower() == feature.lower()), None)
            mapped_data[feature] = float(data[match]) if match is not None else 0.0

        df = pd.DataFrame([mapped_data])

        # -----------------------------
        # 2️⃣ Feature engineering (same as training)
        # -----------------------------
        import numpy as np
        # Age group
        df["AgeGroup"] = pd.cut(df["Age"], bins=[20, 30, 50, 100], labels=[0, 1, 2]).astype(float)
        # New features
        df["BMI_Age"] = df["BMI"] * df["Age"]
        df["Glucose_BMI"] = df["Glucose"] / (df["BMI"] + 1)
        df["Insulin_Glucose"] = df["Insulin"] / (df["Glucose"] + 1)
        df["Glucose_Risk"] = (df["Glucose"] > 120).astype(int)
        df["BMI_Risk"] = (df["BMI"] > 25).astype(int)

        # -----------------------------
        # 3️⃣ Impute missing values
        # -----------------------------
        from sklearn.impute import KNNImputer
        imputer = KNNImputer(n_neighbors=3)
        df_imputed = pd.DataFrame(imputer.fit_transform(df), columns=df.columns)

        # -----------------------------
        # 4️⃣ Ensure all model features are present & in correct order
        # -----------------------------
        expected_features = current_model.feature_names_in_
        for col in expected_features:
            if col not in df_imputed.columns:
                df_imputed[col] = 0.0
        df_imputed = df_imputed[expected_features]

        # -----------------------------
        # 5️⃣ Predict
        # -----------------------------
        if hasattr(current_model, "predict_proba"):
            probability = current_model.predict_proba(df_imputed)[0][1]
        else:
            probability = None

        threshold = 0.5
        if probability is not None:
            result = "Positive" if probability >= threshold else "Negative"
            risk = "Low" if probability < 0.33 else "Medium" if probability < 0.66 else "High"
        else:
            prediction = current_model.predict(df_imputed)[0]
            result = "Positive" if prediction == 1 else "Negative"
            risk = "Unknown"
            probability = 0.0

        # -----------------------------
        # 6️⃣ Return response
        # -----------------------------
        return jsonify({
            "result": result,
            "probability": float(probability),
            "riskScore": risk,
            "description": f"The model predicts {result} with {probability:.2%} confidence. Risk level: {risk}."
        })

    except Exception as e:
        print("Prediction error:", e)
        return jsonify({"error": str(e)}), 500



# -----------------------------
# Route: Switch model
# -----------------------------
@app.route("/switch_model", methods=["POST"])
def switch_model():
    global current_model
    try:
        data = request.json
        model_name = data.get("model", "stacking")
        if model_name not in models:
            return jsonify({"error": f"Model '{model_name}' not found"}), 400
        current_model = models[model_name]
        return jsonify({"status": f"✅ Loaded {model_name} model"})
    except Exception as e:
        print("Model switch error:", e)
        return jsonify({"error": str(e)}), 500

# -----------------------------
if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5001, debug=True)
