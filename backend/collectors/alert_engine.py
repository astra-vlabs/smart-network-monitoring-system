"""
Alert Generation Engine - Evidence-Based Alert System
Generates structured alerts from real observed conditions
NO dummy data - only truth
"""

import os
import sys
import time
import argparse
from datetime import datetime, timedelta
from dotenv import load_dotenv

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
from db.database import execute_query

load_dotenv(os.path.join(os.path.dirname(__file__), '..', '.env'))


class AlertEngine:
    """Evidence-based alert generation"""

    def __init__(self):
        self.alert_rules = {
            'availability': self.check_availability_alerts,
            'performance': self.check_performance_alerts,
            'security': self.check_security_alerts,
            'system': self.check_system_alerts
        }

    def generate_alert(self, device_id, severity, category, title, description, evidence=None):
        """Generate a structured alert with evidence"""
        try:
            # Check if similar alert exists recently (deduplication)
            recent = execute_query("""
                SELECT id FROM anomaly_alerts
                WHERE device_id = %s
                AND title = %s
                AND ts > DATE_SUB(NOW(), INTERVAL 5 MINUTE)
                LIMIT 1
            """, (device_id, title))

            if recent:
                # Alert already exists recently, skip
                return False

            # Insert new alert
            execute_query("""
                INSERT INTO anomaly_alerts
                (device_id, ts, severity, category, title, description, evidence, status)
                VALUES (%s, NOW(), %s, %s, %s, %s, %s, 'open')
            """, (device_id, severity, category, title, description, evidence or ''), fetch=False)

            return True
        except Exception as e:
            print(f"[ERROR] Failed to generate alert: {e}")
            return False

    def check_availability_alerts(self):
        """Check device availability and generate alerts"""
        alerts_generated = 0

        try:
            # Check devices that went offline
            offline_devices = execute_query("""
                SELECT d.id, d.ip_address, COALESCE(d.name, d.sys_name, d.ip_address) as device_name,
                       d.status, d.last_seen,
                       TIMESTAMPDIFF(MINUTE, d.last_seen, NOW()) as minutes_offline
                FROM devices d
                WHERE d.status = 'offline'
                AND d.last_seen > DATE_SUB(NOW(), INTERVAL 1 HOUR)
                AND d.last_seen < DATE_SUB(NOW(), INTERVAL 3 MINUTE)
            """)

            for device in offline_devices:
                title = f"Device Offline: {device['device_name']}"
                description = f"Device has been offline for {device['minutes_offline']} minutes"
                evidence = f"Last seen: {device['last_seen']}, IP: {device['ip_address']}"

                if self.generate_alert(
                    device['id'], 'critical', 'availability',
                    title, description, evidence
                ):
                    alerts_generated += 1

            # Check devices that came back online
            online_devices = execute_query("""
                SELECT d.id, COALESCE(d.name, d.sys_name, d.ip_address) as device_name,
                       d.status, d.last_seen
                FROM devices d
                WHERE d.status = 'online'
                AND d.last_seen > DATE_SUB(NOW(), INTERVAL 2 MINUTE)
                AND EXISTS (
                    SELECT 1 FROM anomaly_alerts a
                    WHERE a.device_id = d.id
                    AND a.category = 'availability'
                    AND a.status = 'open'
                    AND a.ts > DATE_SUB(NOW(), INTERVAL 1 HOUR)
                )
            """)

            for device in online_devices:
                title = f"Device Recovered: {device['device_name']}"
                description = "Device is back online"
                evidence = f"Recovered at: {device['last_seen']}"

                if self.generate_alert(
                    device['id'], 'info', 'availability',
                    title, description, evidence
                ):
                    # Mark previous offline alerts as resolved
                    execute_query("""
                        UPDATE anomaly_alerts
                        SET status = 'resolved', resolved_at = NOW()
                        WHERE device_id = %s
                        AND category = 'availability'
                        AND status = 'open'
                    """, (device['id'],), fetch=False)
                    alerts_generated += 1

        except Exception as e:
            print(f"[ERROR] Availability check failed: {e}")

        return alerts_generated

    def check_performance_alerts(self):
        """Check performance metrics and generate alerts"""
        alerts_generated = 0

        try:
            # High CPU usage
            high_cpu = execute_query("""
                SELECT m.device_id, d.ip_address,
                       COALESCE(d.name, d.sys_name, d.ip_address) as device_name,
                       AVG(m.cpu_usage) as avg_cpu,
                       MAX(m.cpu_usage) as max_cpu
                FROM snmp_metrics m
                JOIN devices d ON m.device_id = d.id
                WHERE m.ts > DATE_SUB(NOW(), INTERVAL 5 MINUTE)
                AND m.cpu_usage > 0
                GROUP BY m.device_id, d.ip_address, device_name
                HAVING avg_cpu > 85
            """)

            for device in high_cpu:
                title = f"High CPU Usage: {device['device_name']}"
                description = f"CPU usage averaged {device['avg_cpu']:.1f}% (max {device['max_cpu']:.1f}%) over last 5 minutes"
                evidence = f"Device: {device['ip_address']}, Threshold: 85%"

                if self.generate_alert(
                    device['device_id'], 'warning', 'performance',
                    title, description, evidence
                ):
                    alerts_generated += 1

            # High RAM usage
            high_ram = execute_query("""
                SELECT m.device_id, d.ip_address,
                       COALESCE(d.name, d.sys_name, d.ip_address) as device_name,
                       AVG(m.ram_usage) as avg_ram,
                       MAX(m.ram_usage) as max_ram
                FROM snmp_metrics m
                JOIN devices d ON m.device_id = d.id
                WHERE m.ts > DATE_SUB(NOW(), INTERVAL 5 MINUTE)
                AND m.ram_usage > 0
                GROUP BY m.device_id, d.ip_address, device_name
                HAVING avg_ram > 90
            """)

            for device in high_ram:
                title = f"High Memory Usage: {device['device_name']}"
                description = f"Memory usage averaged {device['avg_ram']:.1f}% (max {device['max_ram']:.1f}%) over last 5 minutes"
                evidence = f"Device: {device['ip_address']}, Threshold: 90%"

                if self.generate_alert(
                    device['device_id'], 'warning', 'performance',
                    title, description, evidence
                ):
                    alerts_generated += 1

            # High latency (stored in snmp_metrics temporarily by latency_monitor)
            # Note: We're using in_octets field temporarily to store latency (ms * 100)
            high_latency = execute_query("""
                SELECT m.device_id, d.ip_address,
                       COALESCE(d.name, d.sys_name, d.ip_address) as device_name,
                       AVG(m.in_octets / 100.0) as avg_latency,
                       MAX(m.in_octets / 100.0) as max_latency
                FROM snmp_metrics m
                JOIN devices d ON m.device_id = d.id
                WHERE m.ts > DATE_SUB(NOW(), INTERVAL 5 MINUTE)
                AND m.cpu_usage = 0
                AND m.ram_usage = 0
                AND m.in_octets > 0
                GROUP BY m.device_id, d.ip_address, device_name
                HAVING avg_latency > 100
            """)

            for device in high_latency:
                title = f"High Latency: {device['device_name']}"
                description = f"Latency averaged {device['avg_latency']:.1f}ms (max {device['max_latency']:.1f}ms) over last 5 minutes"
                evidence = f"Device: {device['ip_address']}, Threshold: 100ms"

                if self.generate_alert(
                    device['device_id'], 'warning', 'performance',
                    title, description, evidence
                ):
                    alerts_generated += 1

        except Exception as e:
            print(f"[ERROR] Performance check failed: {e}")

        return alerts_generated

    def check_security_alerts(self):
        """Check for security-related events"""
        alerts_generated = 0

        try:
            # New devices discovered
            new_devices = execute_query("""
                SELECT id, ip_address,
                       COALESCE(name, sys_name, ip_address) as device_name,
                       discovery_source, created_at
                FROM devices
                WHERE created_at > DATE_SUB(NOW(), INTERVAL 5 MINUTE)
                AND discovery_source NOT IN ('baseline_host', 'baseline_gateway')
            """)

            for device in new_devices:
                title = f"New Device Detected: {device['device_name']}"
                description = f"A new device appeared on the network"
                evidence = f"IP: {device['ip_address']}, Source: {device['discovery_source']}, First seen: {device['created_at']}"

                if self.generate_alert(
                    device['id'], 'info', 'security',
                    title, description, evidence
                ):
                    alerts_generated += 1

        except Exception as e:
            print(f"[ERROR] Security check failed: {e}")

        return alerts_generated

    def check_system_alerts(self):
        """Check system health (collectors, database, etc.)"""
        alerts_generated = 0

        try:
            # Check for stale metrics (collectors might be down)
            stale_check = execute_query("""
                SELECT
                    COUNT(DISTINCT device_id) as devices_with_data,
                    MAX(ts) as last_metric_time,
                    TIMESTAMPDIFF(MINUTE, MAX(ts), NOW()) as minutes_since_last
                FROM snmp_metrics
                WHERE ts > DATE_SUB(NOW(), INTERVAL 10 MINUTE)
            """)

            if stale_check and stale_check[0]['minutes_since_last'] > 3:
                title = "Metric Collection Stale"
                description = f"No new metrics received in {stale_check[0]['minutes_since_last']} minutes"
                evidence = f"Last metric at: {stale_check[0]['last_metric_time']}"

                if self.generate_alert(
                    None, 'warning', 'system',
                    title, description, evidence
                ):
                    alerts_generated += 1

        except Exception as e:
            print(f"[ERROR] System check failed: {e}")

        return alerts_generated

    def run_all_checks(self):
        """Run all alert checks"""
        print(f"\n[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] Running alert checks...")

        total_alerts = 0
        for category, check_func in self.alert_rules.items():
            try:
                count = check_func()
                if count > 0:
                    print(f"  [{category}] Generated {count} alert(s)")
                total_alerts += count
            except Exception as e:
                print(f"  [ERROR] {category} check failed: {e}")

        if total_alerts == 0:
            print("  [OK] No new alerts")
        else:
            print(f"  [+] Total alerts generated: {total_alerts}")

        return total_alerts


def main():
    parser = argparse.ArgumentParser(description='Alert Generation Engine')
    parser.add_argument('--loop', type=int, metavar='SECONDS',
                        help='Run continuously, checking every N seconds (e.g., --loop 60)')
    parser.add_argument('--once', action='store_true',
                        help='Run once and exit')
    args = parser.parse_args()

    engine = AlertEngine()

    if args.once or not args.loop:
        # Single run
        engine.run_all_checks()
    else:
        # Continuous loop
        print("="*70)
        print("  Alert Engine - Continuous Monitoring")
        print(f"  Check interval: {args.loop} seconds")
        print(f"  Press Ctrl+C to stop")
        print("="*70)

        cycle = 1
        try:
            while True:
                print(f"\n[Cycle {cycle}]")
                engine.run_all_checks()
                cycle += 1
                time.sleep(args.loop)
        except KeyboardInterrupt:
            print("\n\n[*] Alert engine stopped by user.")


if __name__ == "__main__":
    main()
