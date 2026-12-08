"""Feature Builder - Extracts and combines features for anomaly detection"""

import os
import sys
from datetime import datetime, timedelta
import pandas as pd
import numpy as np
from dotenv import load_dotenv

# Add parent directory to path for imports
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from db.database import execute_query, get_all_devices

load_dotenv(os.path.join(os.path.dirname(__file__), '..', '.env'))


def get_snmp_features(start_time, end_time):
    """Get SNMP features aggregated per device per minute"""
    query = """
        SELECT
            device_id,
            DATE_FORMAT(ts, '%Y-%m-%d %H:%i:00') as ts_bucket,
            AVG(cpu_usage) as avg_cpu,
            MAX(cpu_usage) as max_cpu,
            AVG(ram_usage) as avg_ram,
            AVG(in_octets) as avg_in_octets,
            AVG(out_octets) as avg_out_octets,
            SUM(in_errors) as total_in_errors,
            SUM(out_errors) as total_out_errors,
            SUM(in_discards) as total_in_discards,
            SUM(out_discards) as total_out_discards
        FROM snmp_metrics
        WHERE ts BETWEEN %s AND %s
        GROUP BY device_id, ts_bucket
        ORDER BY device_id, ts_bucket
    """
    results = execute_query(query, (start_time, end_time))
    return pd.DataFrame(results) if results else pd.DataFrame()


def get_netflow_features(start_time, end_time):
    """Get NetFlow features aggregated per minute"""
    query = """
        SELECT
            DATE_FORMAT(ts_bucket, '%Y-%m-%d %H:%i:00') as ts_bucket,
            SUM(bytes) as total_bytes,
            SUM(packets) as total_packets,
            COUNT(DISTINCT src_ip) as unique_src_ips,
            COUNT(DISTINCT dst_ip) as unique_dst_ips,
            COUNT(DISTINCT dst_port) as unique_dst_ports,
            COUNT(DISTINCT protocol) as unique_protocols,
            COUNT(*) as flow_count
        FROM netflow_summary
        WHERE ts_bucket BETWEEN %s AND %s
        GROUP BY ts_bucket
        ORDER BY ts_bucket
    """
    results = execute_query(query, (start_time, end_time))
    return pd.DataFrame(results) if results else pd.DataFrame()


def get_syslog_features(start_time, end_time):
    """Get syslog event counts per device per minute"""
    query = """
        SELECT
            device_id,
            DATE_FORMAT(ts, '%Y-%m-%d %H:%i:00') as ts_bucket,
            COUNT(*) as event_count,
            SUM(CASE WHEN severity <= 3 THEN 1 ELSE 0 END) as critical_events,
            SUM(CASE WHEN severity = 4 THEN 1 ELSE 0 END) as warning_events,
            SUM(CASE WHEN event_type = 'LINK_DOWN' THEN 1 ELSE 0 END) as link_down_count,
            SUM(CASE WHEN event_type = 'AUTH_FAIL' THEN 1 ELSE 0 END) as auth_fail_count,
            SUM(CASE WHEN event_type = 'FIREWALL_DENY' THEN 1 ELSE 0 END) as firewall_deny_count
        FROM syslog_events
        WHERE ts BETWEEN %s AND %s
        GROUP BY device_id, ts_bucket
        ORDER BY device_id, ts_bucket
    """
    results = execute_query(query, (start_time, end_time))
    return pd.DataFrame(results) if results else pd.DataFrame()


def build_device_features(start_time, end_time, device_id=None):
    """Build combined features per device per minute"""
    print(f"Building features from {start_time} to {end_time}")

    # Get raw features
    snmp_df = get_snmp_features(start_time, end_time)
    netflow_df = get_netflow_features(start_time, end_time)
    syslog_df = get_syslog_features(start_time, end_time)

    print(f"  SNMP records: {len(snmp_df)}")
    print(f"  NetFlow records: {len(netflow_df)}")
    print(f"  Syslog records: {len(syslog_df)}")

    if snmp_df.empty:
        print("No SNMP data available")
        return pd.DataFrame()

    # Start with SNMP as base (has device_id)
    features_df = snmp_df.copy()

    # Merge NetFlow data (no device_id, so just by timestamp)
    if not netflow_df.empty:
        features_df = features_df.merge(
            netflow_df,
            on='ts_bucket',
            how='left'
        )

    # Merge Syslog data (has device_id)
    if not syslog_df.empty:
        features_df = features_df.merge(
            syslog_df,
            on=['device_id', 'ts_bucket'],
            how='left'
        )

    # Fill NaN values with 0
    features_df = features_df.fillna(0)

    # Convert Decimal types to float (MySQL returns Decimal for aggregations)
    for col in features_df.columns:
        if features_df[col].dtype == object:
            try:
                features_df[col] = features_df[col].astype(float)
            except (ValueError, TypeError):
                pass

    # Filter by device if specified
    if device_id:
        features_df = features_df[features_df['device_id'] == device_id]

    # Calculate derived features
    if not features_df.empty:
        # Traffic delta (bytes per minute)
        features_df['traffic_total'] = features_df['avg_in_octets'] + features_df['avg_out_octets']

        # Error rate
        features_df['error_rate'] = (
            features_df['total_in_errors'] + features_df['total_out_errors']
        ) / (features_df['traffic_total'] + 1) * 100

        # Discard rate
        features_df['discard_rate'] = (
            features_df['total_in_discards'] + features_df['total_out_discards']
        ) / (features_df['traffic_total'] + 1) * 100

        # Flow intensity (packets per flow)
        if 'total_packets' in features_df.columns and 'flow_count' in features_df.columns:
            features_df['packets_per_flow'] = features_df['total_packets'] / (features_df['flow_count'] + 1)

    print(f"  Total features built: {len(features_df)}")
    return features_df


def get_feature_columns():
    """Get list of feature columns for model training"""
    return [
        'avg_cpu',
        'max_cpu',
        'avg_ram',
        'avg_in_octets',
        'avg_out_octets',
        'total_in_errors',
        'total_out_errors',
        'total_in_discards',
        'total_out_discards',
        'total_bytes',
        'total_packets',
        'unique_src_ips',
        'unique_dst_ips',
        'unique_dst_ports',
        'unique_protocols',
        'flow_count',
        'event_count',
        'critical_events',
        'warning_events',
        'link_down_count',
        'auth_fail_count',
        'firewall_deny_count',
        'traffic_total',
        'error_rate',
        'discard_rate',
        'packets_per_flow'
    ]


def prepare_training_data(features_df):
    """Prepare data for model training"""
    feature_cols = get_feature_columns()

    # Only use columns that exist in the dataframe
    available_cols = [col for col in feature_cols if col in features_df.columns]

    X = features_df[available_cols].copy()

    # Replace inf with 0
    X = X.replace([np.inf, -np.inf], 0)

    # Fill NaN
    X = X.fillna(0)

    return X, available_cols


def build_features_for_inference(minutes_back=5):
    """Build features for recent data (for live inference)"""
    end_time = datetime.utcnow()
    start_time = end_time - timedelta(minutes=minutes_back)

    features_df = build_device_features(start_time, end_time)

    if features_df.empty:
        return pd.DataFrame(), []

    X, cols = prepare_training_data(features_df)

    # Keep metadata for alert creation
    meta_cols = ['device_id', 'ts_bucket']
    metadata = features_df[meta_cols].copy() if all(c in features_df.columns for c in meta_cols) else pd.DataFrame()

    return X, metadata


if __name__ == "__main__":
    # Test feature building
    print("Testing feature builder...")

    end_time = datetime.utcnow()
    start_time = end_time - timedelta(hours=1)

    features = build_device_features(start_time, end_time)

    if not features.empty:
        print("\nFeature DataFrame:")
        print(features.head())
        print("\nColumns:", list(features.columns))
        print("\nShape:", features.shape)

        X, cols = prepare_training_data(features)
        print("\nTraining data shape:", X.shape)
        print("Training columns:", cols)
    else:
        print("No data available. Run mock_flow_generator.py first.")
