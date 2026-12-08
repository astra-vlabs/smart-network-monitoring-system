"""Inference Engine - Runs anomaly detection on live data"""

import os
import sys
import time
import schedule
from datetime import datetime, timedelta
import numpy as np
from dotenv import load_dotenv

# Add parent directory to path for imports
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from db.database import insert_anomaly_alert, get_all_devices, execute_query
from ai.feature_builder import build_device_features, prepare_training_data, get_feature_columns
from ai.train_model import load_model

load_dotenv(os.path.join(os.path.dirname(__file__), '..', '.env'))

ANOMALY_THRESHOLD = float(os.getenv('ANOMALY_THRESHOLD', -0.5))
INFERENCE_INTERVAL = 60  # seconds


def get_severity_from_score(score):
    """Determine alert severity from anomaly score"""
    if score < -0.8:
        return 'critical'
    elif score < -0.6:
        return 'high'
    elif score < -0.4:
        return 'medium'
    else:
        return 'low'


def get_alert_description(row, score, feature_cols):
    """Generate human-readable alert description"""
    descriptions = []

    # Check for high CPU
    if 'avg_cpu' in feature_cols and row.get('avg_cpu', 0) > 80:
        descriptions.append(f"High CPU usage: {row['avg_cpu']:.1f}%")

    # Check for high RAM
    if 'avg_ram' in feature_cols and row.get('avg_ram', 0) > 90:
        descriptions.append(f"High memory usage: {row['avg_ram']:.1f}%")

    # Check for errors
    total_errors = row.get('total_in_errors', 0) + row.get('total_out_errors', 0)
    if total_errors > 10:
        descriptions.append(f"High error count: {total_errors}")

    # Check for unusual traffic patterns
    if 'unique_dst_ports' in feature_cols and row.get('unique_dst_ports', 0) > 50:
        descriptions.append(f"Unusual port activity: {row['unique_dst_ports']} unique ports")

    if 'unique_dst_ips' in feature_cols and row.get('unique_dst_ips', 0) > 100:
        descriptions.append(f"High destination diversity: {row['unique_dst_ips']} IPs")

    # Check for critical events
    if 'critical_events' in feature_cols and row.get('critical_events', 0) > 0:
        descriptions.append(f"Critical syslog events: {row['critical_events']}")

    if 'link_down_count' in feature_cols and row.get('link_down_count', 0) > 0:
        descriptions.append(f"Link down events: {row['link_down_count']}")

    if 'auth_fail_count' in feature_cols and row.get('auth_fail_count', 0) > 0:
        descriptions.append(f"Authentication failures: {row['auth_fail_count']}")

    if not descriptions:
        descriptions.append("Anomalous behavior pattern detected")

    return "; ".join(descriptions)


def get_alert_type(row, feature_cols):
    """Determine alert type based on features"""
    # Check for potential security issues
    if row.get('auth_fail_count', 0) > 3:
        return 'security_auth'

    if row.get('firewall_deny_count', 0) > 10:
        return 'security_firewall'

    if row.get('unique_dst_ports', 0) > 100:
        return 'security_scan'

    # Check for performance issues
    if row.get('avg_cpu', 0) > 90:
        return 'performance_cpu'

    if row.get('avg_ram', 0) > 95:
        return 'performance_memory'

    if row.get('total_in_errors', 0) + row.get('total_out_errors', 0) > 50:
        return 'performance_errors'

    # Check for availability issues
    if row.get('link_down_count', 0) > 0:
        return 'availability_link'

    # Default
    return 'anomaly_general'


def check_duplicate_alert(device_id, alert_type, minutes=5):
    """Check if similar alert was created recently"""
    query = """
        SELECT COUNT(*) as cnt FROM anomaly_alerts
        WHERE device_id = %s AND alert_type = %s
        AND ts > DATE_SUB(NOW(), INTERVAL %s MINUTE)
        AND status = 'open'
    """
    result = execute_query(query, (device_id, alert_type, minutes))
    return result[0]['cnt'] > 0 if result else False


def run_inference():
    """Run inference on recent data"""
    print(f"\n[{datetime.utcnow()}] Running inference...")

    # Load model
    model, scaler, config = load_model()

    if model is None:
        print("No trained model found. Run train_model.py first.")
        return

    # Get feature columns from config
    if config and 'feature_columns' in config:
        expected_cols = config['feature_columns']
    else:
        expected_cols = get_feature_columns()

    # Build features for last 2 minutes
    end_time = datetime.utcnow()
    start_time = end_time - timedelta(minutes=2)

    features_df = build_device_features(start_time, end_time)

    if features_df.empty:
        print("No recent data to analyze")
        return

    # Prepare features
    X, available_cols = prepare_training_data(features_df)

    # Ensure we have all expected columns
    for col in expected_cols:
        if col not in X.columns:
            X[col] = 0

    # Order columns to match training
    X = X[expected_cols]

    # Scale and predict
    X_scaled = scaler.transform(X) if scaler else X.values
    predictions = model.predict(X_scaled)
    scores = model.decision_function(X_scaled)

    # Process anomalies
    anomaly_count = 0
    alert_count = 0

    for idx, (pred, score) in enumerate(zip(predictions, scores)):
        if pred == -1 and score < ANOMALY_THRESHOLD:
            anomaly_count += 1

            row = features_df.iloc[idx].to_dict()
            device_id = row.get('device_id')
            ts_bucket = row.get('ts_bucket', datetime.utcnow())

            alert_type = get_alert_type(row, expected_cols)
            severity = get_severity_from_score(score)
            description = get_alert_description(row, score, expected_cols)

            # Check for duplicate
            if check_duplicate_alert(device_id, alert_type, minutes=5):
                print(f"  Skipping duplicate alert for device {device_id}")
                continue

            # Get device name for title
            devices = get_all_devices()
            device_name = next((d['name'] for d in devices if d['id'] == device_id), f"Device {device_id}")

            title = f"Anomaly detected on {device_name}"

            # Create alert
            try:
                insert_anomaly_alert(
                    ts=ts_bucket if isinstance(ts_bucket, datetime) else datetime.strptime(ts_bucket, '%Y-%m-%d %H:%M:%S'),
                    device_id=device_id,
                    alert_type=alert_type,
                    score=float(score),
                    severity=severity,
                    title=title,
                    description=description
                )
                alert_count += 1
                print(f"  ALERT [{severity.upper()}]: {title} (score: {score:.4f})")
                print(f"    {description}")

            except Exception as e:
                print(f"  Error creating alert: {e}")

    print(f"Inference complete: {len(features_df)} samples, {anomaly_count} anomalies, {alert_count} new alerts")


def run_continuous():
    """Run inference continuously on a schedule"""
    print("=" * 50)
    print("Smart Network Monitor - Inference Engine")
    print("=" * 50)
    print(f"Threshold: {ANOMALY_THRESHOLD}")
    print(f"Interval: {INFERENCE_INTERVAL} seconds")
    print()

    # Initial run
    run_inference()

    # Schedule regular runs
    schedule.every(INFERENCE_INTERVAL).seconds.do(run_inference)

    print(f"\nScheduler started. Running every {INFERENCE_INTERVAL} seconds...")
    print("Press Ctrl+C to stop.\n")

    try:
        while True:
            schedule.run_pending()
            time.sleep(1)
    except KeyboardInterrupt:
        print("\nStopping inference engine...")


def main():
    """Main entry point"""
    if len(sys.argv) > 1 and sys.argv[1] == '--once':
        run_inference()
    else:
        run_continuous()


if __name__ == "__main__":
    main()
