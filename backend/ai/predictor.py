"""
Predictive Analytics Engine
Forecasts network trends and predicts potential issues
Uses time series analysis for proactive capacity planning
"""

import os
import sys
import json
import warnings
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Tuple
import numpy as np
from dotenv import load_dotenv

warnings.filterwarnings('ignore')

# Add parent directory to path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
from db.database import execute_query

load_dotenv(os.path.join(os.path.dirname(__file__), '..', '.env'))


class TrendPredictor:
    """Predicts future metric values using statistical methods"""

    def __init__(self):
        self._ensure_tables()
        self.forecast_hours = int(os.getenv('FORECAST_HOURS', '24'))

    def _ensure_tables(self):
        """Create prediction tables if not exist"""
        try:
            execute_query("""
                CREATE TABLE IF NOT EXISTS metric_predictions (
                    id INT AUTO_INCREMENT PRIMARY KEY,
                    device_id INT,
                    metric_name VARCHAR(50),
                    prediction_time DATETIME,
                    predicted_value FLOAT,
                    confidence_low FLOAT,
                    confidence_high FLOAT,
                    model_type VARCHAR(50),
                    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                    INDEX idx_device (device_id),
                    INDEX idx_metric (metric_name),
                    INDEX idx_time (prediction_time)
                )
            """, fetch=False)

            execute_query("""
                CREATE TABLE IF NOT EXISTS capacity_forecasts (
                    id INT AUTO_INCREMENT PRIMARY KEY,
                    device_id INT,
                    metric_name VARCHAR(50),
                    current_value FLOAT,
                    threshold FLOAT,
                    predicted_breach_date DATE,
                    days_until_breach INT,
                    growth_rate FLOAT,
                    confidence FLOAT,
                    recommendation TEXT,
                    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                    INDEX idx_device (device_id),
                    INDEX idx_breach (predicted_breach_date)
                )
            """, fetch=False)
        except Exception as e:
            print(f"Warning: Could not create tables: {e}")

    def get_historical_data(self, device_id: int, metric: str, days: int = 7) -> Tuple[List, List]:
        """Get historical metric data for analysis"""
        try:
            # Map metric names to database columns
            metric_map = {
                'cpu': 'cpu_usage',
                'ram': 'ram_usage',
                'traffic_in': 'traffic_in',
                'traffic_out': 'traffic_out',
                'errors': 'errors_in + errors_out'
            }

            column = metric_map.get(metric, metric)

            data = execute_query(f"""
                SELECT
                    ts,
                    {column} as value
                FROM snmp_metrics
                WHERE device_id = %s
                AND ts >= DATE_SUB(NOW(), INTERVAL %s DAY)
                ORDER BY ts ASC
            """, (device_id, days))

            if not data:
                return [], []

            timestamps = [row['ts'] for row in data]
            values = [float(row['value'] or 0) for row in data]

            return timestamps, values
        except Exception as e:
            print(f"Error getting historical data: {e}")
            return [], []

    def calculate_trend(self, values: List[float]) -> Tuple[float, float, float]:
        """
        Calculate linear trend using least squares regression
        Returns: slope, intercept, r_squared
        """
        if len(values) < 2:
            return 0, 0, 0

        n = len(values)
        x = np.arange(n)
        y = np.array(values)

        # Remove NaN and infinite values
        mask = np.isfinite(y)
        if mask.sum() < 2:
            return 0, 0, 0

        x = x[mask]
        y = y[mask]
        n = len(x)

        # Calculate linear regression
        sum_x = np.sum(x)
        sum_y = np.sum(y)
        sum_xy = np.sum(x * y)
        sum_xx = np.sum(x * x)
        sum_yy = np.sum(y * y)

        denominator = n * sum_xx - sum_x * sum_x
        if denominator == 0:
            return 0, np.mean(y), 0

        slope = (n * sum_xy - sum_x * sum_y) / denominator
        intercept = (sum_y - slope * sum_x) / n

        # R-squared
        y_pred = slope * x + intercept
        ss_res = np.sum((y - y_pred) ** 2)
        ss_tot = np.sum((y - np.mean(y)) ** 2)
        r_squared = 1 - (ss_res / ss_tot) if ss_tot > 0 else 0

        return float(slope), float(intercept), float(r_squared)

    def moving_average(self, values: List[float], window: int = 5) -> List[float]:
        """Calculate moving average"""
        if len(values) < window:
            return values

        result = []
        for i in range(len(values)):
            start = max(0, i - window + 1)
            result.append(np.mean(values[start:i+1]))

        return result

    def exponential_smoothing(self, values: List[float], alpha: float = 0.3) -> List[float]:
        """Simple exponential smoothing"""
        if not values:
            return []

        result = [values[0]]
        for i in range(1, len(values)):
            result.append(alpha * values[i] + (1 - alpha) * result[-1])

        return result

    def forecast_metric(self, device_id: int, metric: str, hours_ahead: int = 24) -> Dict:
        """Forecast a metric for a device"""
        timestamps, values = self.get_historical_data(device_id, metric, days=7)

        if len(values) < 10:
            return {'error': 'Insufficient data for forecasting'}

        # Smooth the data
        smoothed = self.exponential_smoothing(values, alpha=0.3)

        # Calculate trend
        slope, intercept, r_squared = self.calculate_trend(smoothed)

        # Current statistics
        current_avg = np.mean(values[-60:]) if len(values) >= 60 else np.mean(values)
        current_std = np.std(values[-60:]) if len(values) >= 60 else np.std(values)

        # Forecast future values
        current_n = len(smoothed)
        forecast_points = hours_ahead * 60  # minute-level forecast
        step = max(1, forecast_points // 24)  # Sample every hour

        forecasts = []
        for i in range(0, forecast_points, step):
            future_n = current_n + i
            predicted = slope * future_n + intercept

            # Add confidence interval (based on historical std)
            confidence = max(0.1, r_squared) * current_std * 2

            forecast_time = datetime.now() + timedelta(minutes=i)
            forecasts.append({
                'time': forecast_time.isoformat(),
                'value': max(0, predicted),  # No negative values
                'confidence_low': max(0, predicted - confidence),
                'confidence_high': predicted + confidence
            })

        # Determine trend direction
        if slope > 0.01:
            trend = 'increasing'
        elif slope < -0.01:
            trend = 'decreasing'
        else:
            trend = 'stable'

        return {
            'metric': metric,
            'device_id': device_id,
            'current_avg': current_avg,
            'current_std': current_std,
            'trend': trend,
            'slope': slope,
            'r_squared': r_squared,
            'forecasts': forecasts,
            'generated_at': datetime.now().isoformat()
        }

    def predict_capacity_breach(self, device_id: int, metric: str, threshold: float) -> Optional[Dict]:
        """Predict when a metric will breach a threshold"""
        timestamps, values = self.get_historical_data(device_id, metric, days=30)

        if len(values) < 100:
            return None

        # Calculate trend
        slope, intercept, r_squared = self.calculate_trend(values)

        if slope <= 0:
            return None  # No growth, no breach predicted

        current_value = np.mean(values[-60:]) if len(values) >= 60 else values[-1]

        if current_value >= threshold:
            return {
                'status': 'breached',
                'current_value': current_value,
                'threshold': threshold,
                'message': 'Threshold already breached'
            }

        # Calculate time to breach
        # threshold = slope * future_n + intercept
        # future_n = (threshold - intercept) / slope
        current_n = len(values)
        breach_n = (threshold - intercept) / slope

        if breach_n <= current_n:
            return None  # Already passed or invalid

        minutes_until_breach = breach_n - current_n
        days_until_breach = minutes_until_breach / (60 * 24)

        if days_until_breach > 365:
            return None  # Too far in the future

        breach_date = datetime.now() + timedelta(minutes=minutes_until_breach)

        # Growth rate per day
        daily_growth = slope * 60 * 24

        return {
            'status': 'predicted',
            'metric': metric,
            'device_id': device_id,
            'current_value': current_value,
            'threshold': threshold,
            'predicted_breach_date': breach_date.strftime('%Y-%m-%d'),
            'days_until_breach': int(days_until_breach),
            'growth_rate_per_day': daily_growth,
            'confidence': r_squared,
            'recommendation': self._generate_capacity_recommendation(metric, days_until_breach, daily_growth)
        }

    def _generate_capacity_recommendation(self, metric: str, days: int, growth_rate: float) -> str:
        """Generate capacity planning recommendation"""
        urgency = 'immediately' if days < 7 else ('soon' if days < 30 else 'plan for future')

        recommendations = {
            'cpu': f"CPU capacity will be exhausted in {days} days. Consider upgrading hardware or load balancing {urgency}.",
            'ram': f"Memory will be exhausted in {days} days. Add memory or optimize applications {urgency}.",
            'traffic_in': f"Inbound bandwidth capacity will be reached in {days} days. Upgrade network links {urgency}.",
            'traffic_out': f"Outbound bandwidth capacity will be reached in {days} days. Upgrade network links {urgency}."
        }

        return recommendations.get(metric, f"Capacity threshold will be breached in {days} days. Plan upgrades {urgency}.")

    def save_forecast(self, device_id: int, metric: str, forecast: Dict):
        """Save forecast to database"""
        try:
            for point in forecast.get('forecasts', [])[:24]:  # Save hourly points
                execute_query("""
                    INSERT INTO metric_predictions
                    (device_id, metric_name, prediction_time, predicted_value,
                     confidence_low, confidence_high, model_type)
                    VALUES (%s, %s, %s, %s, %s, %s, 'linear_trend')
                """, (
                    device_id, metric,
                    point['time'],
                    point['value'],
                    point['confidence_low'],
                    point['confidence_high']
                ), fetch=False)
        except Exception as e:
            print(f"Error saving forecast: {e}")

    def save_capacity_forecast(self, forecast: Dict):
        """Save capacity forecast to database"""
        try:
            execute_query("""
                INSERT INTO capacity_forecasts
                (device_id, metric_name, current_value, threshold,
                 predicted_breach_date, days_until_breach, growth_rate,
                 confidence, recommendation)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
            """, (
                forecast['device_id'],
                forecast['metric'],
                forecast['current_value'],
                forecast['threshold'],
                forecast['predicted_breach_date'],
                forecast['days_until_breach'],
                forecast['growth_rate_per_day'],
                forecast['confidence'],
                forecast['recommendation']
            ), fetch=False)
        except Exception as e:
            print(f"Error saving capacity forecast: {e}")

    def analyze_all_devices(self) -> Dict:
        """Analyze all online devices for predictions"""
        devices = execute_query("""
            SELECT id, COALESCE(name, sys_name, ip_address) as name
            FROM devices
            WHERE status IN ('online', 'verified')
        """)

        results = {
            'forecasts': [],
            'capacity_alerts': []
        }

        metrics = ['cpu', 'ram', 'traffic_in', 'traffic_out']
        thresholds = {
            'cpu': 90,
            'ram': 95,
            'traffic_in': None,  # Calculated from interface speed
            'traffic_out': None
        }

        for device in devices or []:
            print(f"\nAnalyzing {device['name']}...")

            for metric in metrics:
                # Forecast
                forecast = self.forecast_metric(device['id'], metric, self.forecast_hours)
                if 'error' not in forecast:
                    results['forecasts'].append({
                        'device_id': device['id'],
                        'device_name': device['name'],
                        'metric': metric,
                        'trend': forecast['trend'],
                        'current_avg': forecast['current_avg']
                    })
                    self.save_forecast(device['id'], metric, forecast)
                    print(f"  {metric}: {forecast['trend']} (avg: {forecast['current_avg']:.1f})")

                # Capacity check
                threshold = thresholds.get(metric)
                if threshold:
                    capacity = self.predict_capacity_breach(device['id'], metric, threshold)
                    if capacity and capacity.get('status') == 'predicted':
                        results['capacity_alerts'].append({
                            'device_id': device['id'],
                            'device_name': device['name'],
                            **capacity
                        })
                        self.save_capacity_forecast(capacity)
                        print(f"  WARNING: {metric} will breach {threshold}% in {capacity['days_until_breach']} days")

        return results

    def get_capacity_alerts(self, days_threshold: int = 30) -> List[Dict]:
        """Get upcoming capacity breaches"""
        try:
            alerts = execute_query("""
                SELECT cf.*, d.ip_address, COALESCE(d.name, d.sys_name, d.ip_address) as device_name
                FROM capacity_forecasts cf
                LEFT JOIN devices d ON cf.device_id = d.id
                WHERE cf.days_until_breach <= %s
                AND cf.created_at >= DATE_SUB(NOW(), INTERVAL 1 DAY)
                ORDER BY cf.days_until_breach ASC
            """, (days_threshold,))

            return [dict(a) for a in alerts] if alerts else []
        except:
            return []

    def get_device_forecast(self, device_id: int, metric: str) -> List[Dict]:
        """Get forecast for specific device and metric"""
        try:
            forecasts = execute_query("""
                SELECT prediction_time, predicted_value, confidence_low, confidence_high
                FROM metric_predictions
                WHERE device_id = %s AND metric_name = %s
                AND prediction_time > NOW()
                ORDER BY prediction_time ASC
                LIMIT 48
            """, (device_id, metric))

            return [dict(f) for f in forecasts] if forecasts else []
        except:
            return []


def main():
    """Run predictor"""
    print("=" * 50)
    print("Smart Network Monitor - Predictive Analytics")
    print("=" * 50)

    predictor = TrendPredictor()

    if '--analyze' in sys.argv:
        print("\nAnalyzing all devices...")
        results = predictor.analyze_all_devices()
        print(f"\nGenerated {len(results['forecasts'])} forecasts")
        print(f"Found {len(results['capacity_alerts'])} capacity alerts")

    elif '--capacity' in sys.argv:
        print("\nCapacity alerts (next 30 days):")
        alerts = predictor.get_capacity_alerts(30)
        for alert in alerts:
            print(f"\n[{alert['metric'].upper()}] {alert['device_name']}")
            print(f"  Current: {alert['current_value']:.1f}%")
            print(f"  Threshold: {alert['threshold']}%")
            print(f"  Days until breach: {alert['days_until_breach']}")
            print(f"  {alert['recommendation']}")

    elif '--forecast' in sys.argv and len(sys.argv) >= 4:
        device_id = int(sys.argv[3])
        metric = sys.argv[4] if len(sys.argv) > 4 else 'cpu'
        print(f"\nForecasting {metric} for device {device_id}...")
        forecast = predictor.forecast_metric(device_id, metric)
        print(json.dumps(forecast, indent=2, default=str))

    else:
        print("\nUsage:")
        print("  python predictor.py --analyze              Analyze all devices")
        print("  python predictor.py --capacity             Show capacity alerts")
        print("  python predictor.py --forecast <id> <metric>  Forecast specific metric")


if __name__ == "__main__":
    main()
