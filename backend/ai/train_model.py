"""Model Training - Trains Isolation Forest model for anomaly detection"""

import os
import sys
import json
from datetime import datetime, timedelta
import numpy as np
import joblib
from sklearn.ensemble import IsolationForest
from sklearn.preprocessing import StandardScaler
from dotenv import load_dotenv

# Add parent directory to path for imports
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from db.database import save_model_info, get_active_model
from ai.feature_builder import build_device_features, prepare_training_data

load_dotenv(os.path.join(os.path.dirname(__file__), '..', '.env'))

# Use absolute path for models directory
MODEL_PATH = os.path.join(os.path.dirname(__file__), 'models')
TRAINING_WINDOW = int(os.getenv('TRAINING_WINDOW_MINUTES', 60))


def train_isolation_forest(X, contamination=0.1, n_estimators=100, random_state=42):
    """Train an Isolation Forest model"""
    print(f"Training Isolation Forest...")
    print(f"  Samples: {len(X)}")
    print(f"  Features: {X.shape[1]}")
    print(f"  Contamination: {contamination}")
    print(f"  Estimators: {n_estimators}")

    # Scale features
    scaler = StandardScaler()
    X_scaled = scaler.fit_transform(X)

    # Train model
    model = IsolationForest(
        n_estimators=n_estimators,
        contamination=contamination,
        random_state=random_state,
        n_jobs=-1,
        verbose=1
    )

    model.fit(X_scaled)

    return model, scaler


def save_model(model, scaler, feature_columns, version=None):
    """Save model and scaler to disk"""
    if version is None:
        version = datetime.utcnow().strftime('%Y%m%d_%H%M%S')

    # Ensure directory exists
    os.makedirs(MODEL_PATH, exist_ok=True)

    model_file = os.path.join(MODEL_PATH, f'model_{version}.joblib')
    scaler_file = os.path.join(MODEL_PATH, f'scaler_{version}.joblib')
    config_file = os.path.join(MODEL_PATH, f'config_{version}.json')

    # Save model and scaler
    joblib.dump(model, model_file)
    joblib.dump(scaler, scaler_file)

    # Save feature configuration
    config = {
        'version': version,
        'feature_columns': feature_columns,
        'model_file': model_file,
        'scaler_file': scaler_file,
        'trained_at': datetime.utcnow().isoformat()
    }

    with open(config_file, 'w') as f:
        json.dump(config, f, indent=2)

    print(f"Model saved: {model_file}")
    print(f"Scaler saved: {scaler_file}")
    print(f"Config saved: {config_file}")

    return model_file, scaler_file, config_file


def load_model(version=None):
    """Load model and scaler from disk"""
    import glob

    if version is None:
        # Get active model from database
        active = get_active_model()
        if active:
            version = active['model_version']
        else:
            # Find latest model
            models = glob.glob(os.path.join(MODEL_PATH, 'model_*.joblib'))
            if not models:
                return None, None, None
            model_file = max(models, key=os.path.getctime)
            version = os.path.basename(model_file).replace('model_', '').replace('.joblib', '')

    # Always construct path from MODEL_PATH
    model_file = os.path.join(MODEL_PATH, f'model_{version}.joblib')

    scaler_file = os.path.join(MODEL_PATH, f'scaler_{version}.joblib')
    config_file = os.path.join(MODEL_PATH, f'config_{version}.json')

    if not os.path.exists(model_file):
        print(f"Model not found: {model_file}")
        return None, None, None

    model = joblib.load(model_file)
    scaler = joblib.load(scaler_file) if os.path.exists(scaler_file) else None

    config = None
    if os.path.exists(config_file):
        with open(config_file, 'r') as f:
            config = json.load(f)

    print(f"Loaded model version: {version}")
    return model, scaler, config


def train_on_historical_data(hours=1, contamination=0.1):
    """Train model on historical data"""
    end_time = datetime.utcnow()
    start_time = end_time - timedelta(hours=hours)

    print(f"Training on data from {start_time} to {end_time}")
    print(f"Window: {hours} hour(s)")

    # Build features
    features_df = build_device_features(start_time, end_time)

    if features_df.empty or len(features_df) < 10:
        print("Not enough data for training. Need at least 10 samples.")
        print("Run mock_flow_generator.py to generate sample data.")
        return None

    # Prepare training data
    X, feature_columns = prepare_training_data(features_df)

    print(f"\nTraining data prepared:")
    print(f"  Samples: {len(X)}")
    print(f"  Features: {len(feature_columns)}")

    # Train model
    model, scaler = train_isolation_forest(X, contamination=contamination)

    # Generate version
    version = datetime.utcnow().strftime('%Y%m%d_%H%M%S')

    # Save model
    model_file, scaler_file, config_file = save_model(model, scaler, feature_columns, version)

    # Save to database
    params = json.dumps({
        'contamination': contamination,
        'n_estimators': 100,
        'training_window_hours': hours
    })

    save_model_info(
        version=version,
        model_type='IsolationForest',
        samples=len(X),
        params=params,
        file_path=model_file
    )

    print(f"\nModel training complete!")
    print(f"Version: {version}")

    # Test prediction
    print("\nTesting model on training data...")
    X_scaled = scaler.transform(X)
    predictions = model.predict(X_scaled)
    scores = model.decision_function(X_scaled)

    anomaly_count = (predictions == -1).sum()
    print(f"Detected {anomaly_count} anomalies in training data ({anomaly_count/len(X)*100:.1f}%)")
    print(f"Score range: {scores.min():.4f} to {scores.max():.4f}")

    return version


def main():
    """Main entry point"""
    print("=" * 50)
    print("Smart Network Monitor - Model Training")
    print("=" * 50)
    print()

    if len(sys.argv) > 1:
        hours = float(sys.argv[1])
    else:
        hours = float(input("Training window in hours (default 1): ") or "1")

    if len(sys.argv) > 2:
        contamination = float(sys.argv[2])
    else:
        contamination = float(input("Contamination factor (default 0.1): ") or "0.1")

    train_on_historical_data(hours=hours, contamination=contamination)


if __name__ == "__main__":
    main()
