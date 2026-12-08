"""
Report Generator - Creates network monitoring reports
Supports multiple formats: PDF, CSV, JSON, HTML
"""

import os
import sys
import json
import csv
from datetime import datetime, timedelta
from typing import Dict, List, Optional
from io import StringIO
from dotenv import load_dotenv

# Add parent directory to path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
from db.database import execute_query

load_dotenv(os.path.join(os.path.dirname(__file__), '..', '.env'))


class ReportGenerator:
    """Generates various network monitoring reports"""

    def __init__(self):
        self.output_dir = os.path.join(os.path.dirname(__file__), '..', '..', 'reports')
        os.makedirs(self.output_dir, exist_ok=True)

    def get_network_summary(self, days: int = 7) -> Dict:
        """Get overall network health summary"""
        try:
            # Device statistics
            devices = execute_query("""
                SELECT
                    COUNT(*) as total,
                    SUM(status = 'online') as online,
                    SUM(status = 'offline') as offline,
                    SUM(status = 'verified') as verified,
                    SUM(status = 'pending') as pending
                FROM devices
            """)

            # Alert statistics
            alerts = execute_query("""
                SELECT
                    COUNT(*) as total,
                    SUM(severity = 'critical') as critical,
                    SUM(severity = 'high') as high,
                    SUM(severity = 'medium') as medium,
                    SUM(status = 'open') as open_alerts
                FROM anomaly_alerts
                WHERE created_at >= DATE_SUB(NOW(), INTERVAL %s DAY)
            """, (days,))

            # Syslog statistics
            syslog = execute_query("""
                SELECT
                    COUNT(*) as total,
                    SUM(event_type = 'LINK_DOWN') as link_down,
                    SUM(event_type = 'AUTH_FAIL') as auth_fail,
                    SUM(severity <= 3) as critical_events
                FROM syslog_events
                WHERE ts >= DATE_SUB(NOW(), INTERVAL %s DAY)
            """, (days,))

            # Average metrics
            metrics = execute_query("""
                SELECT
                    AVG(cpu_usage) as avg_cpu,
                    MAX(cpu_usage) as max_cpu,
                    AVG(ram_usage) as avg_ram,
                    MAX(ram_usage) as max_ram,
                    SUM(traffic_in) as total_traffic_in,
                    SUM(traffic_out) as total_traffic_out,
                    SUM(errors_in + errors_out) as total_errors
                FROM snmp_metrics
                WHERE ts >= DATE_SUB(NOW(), INTERVAL %s DAY)
            """, (days,))

            return {
                'period_days': days,
                'generated_at': datetime.now().isoformat(),
                'devices': dict(devices[0]) if devices else {},
                'alerts': dict(alerts[0]) if alerts else {},
                'syslog': dict(syslog[0]) if syslog else {},
                'metrics': dict(metrics[0]) if metrics else {}
            }
        except Exception as e:
            return {'error': str(e)}

    def get_device_report(self, device_id: int, days: int = 7) -> Dict:
        """Get detailed report for a specific device"""
        try:
            # Device info
            device = execute_query("""
                SELECT d.*,
                    (SELECT COUNT(*) FROM anomaly_alerts WHERE device_id = d.id AND status = 'open') as open_alerts
                FROM devices d
                WHERE d.id = %s
            """, (device_id,))

            if not device:
                return {'error': 'Device not found'}

            device = dict(device[0])

            # Metrics summary
            metrics = execute_query("""
                SELECT
                    AVG(cpu_usage) as avg_cpu,
                    MAX(cpu_usage) as max_cpu,
                    MIN(cpu_usage) as min_cpu,
                    AVG(ram_usage) as avg_ram,
                    MAX(ram_usage) as max_ram,
                    AVG(traffic_in) as avg_traffic_in,
                    AVG(traffic_out) as avg_traffic_out,
                    SUM(errors_in + errors_out) as total_errors,
                    COUNT(*) as sample_count
                FROM snmp_metrics
                WHERE device_id = %s
                AND ts >= DATE_SUB(NOW(), INTERVAL %s DAY)
            """, (device_id, days))

            # Hourly averages for chart
            hourly = execute_query("""
                SELECT
                    DATE_FORMAT(ts, '%%Y-%%m-%%d %%H:00') as hour,
                    AVG(cpu_usage) as cpu,
                    AVG(ram_usage) as ram,
                    AVG(traffic_in) as traffic_in,
                    AVG(traffic_out) as traffic_out
                FROM snmp_metrics
                WHERE device_id = %s
                AND ts >= DATE_SUB(NOW(), INTERVAL %s DAY)
                GROUP BY hour
                ORDER BY hour
            """, (device_id, days))

            # Alerts
            alerts = execute_query("""
                SELECT id, alert_type, severity, description, status, created_at
                FROM anomaly_alerts
                WHERE device_id = %s
                AND created_at >= DATE_SUB(NOW(), INTERVAL %s DAY)
                ORDER BY created_at DESC
                LIMIT 50
            """, (device_id, days))

            # Syslog events
            syslog = execute_query("""
                SELECT ts, severity, event_type, message
                FROM syslog_events
                WHERE device_id = %s
                AND ts >= DATE_SUB(NOW(), INTERVAL %s DAY)
                ORDER BY ts DESC
                LIMIT 100
            """, (device_id, days))

            return {
                'device': device,
                'period_days': days,
                'generated_at': datetime.now().isoformat(),
                'metrics_summary': dict(metrics[0]) if metrics else {},
                'hourly_metrics': [dict(h) for h in hourly] if hourly else [],
                'alerts': [dict(a) for a in alerts] if alerts else [],
                'syslog_events': [dict(s) for s in syslog] if syslog else []
            }
        except Exception as e:
            return {'error': str(e)}

    def get_alert_report(self, days: int = 7, severity: str = None) -> Dict:
        """Get alert analysis report"""
        try:
            where_clause = "WHERE created_at >= DATE_SUB(NOW(), INTERVAL %s DAY)"
            params = [days]

            if severity:
                where_clause += " AND severity = %s"
                params.append(severity)

            # Alert summary by type
            by_type = execute_query(f"""
                SELECT
                    alert_type,
                    COUNT(*) as count,
                    SUM(status = 'open') as open_count
                FROM anomaly_alerts
                {where_clause}
                GROUP BY alert_type
                ORDER BY count DESC
            """, tuple(params))

            # Alert summary by severity
            by_severity = execute_query(f"""
                SELECT
                    severity,
                    COUNT(*) as count,
                    SUM(status = 'open') as open_count
                FROM anomaly_alerts
                {where_clause}
                GROUP BY severity
            """, tuple(params))

            # Top affected devices
            top_devices = execute_query(f"""
                SELECT
                    d.id,
                    COALESCE(d.name, d.sys_name, d.ip_address) as device_name,
                    d.ip_address,
                    COUNT(*) as alert_count
                FROM anomaly_alerts a
                JOIN devices d ON a.device_id = d.id
                {where_clause}
                GROUP BY d.id
                ORDER BY alert_count DESC
                LIMIT 10
            """, tuple(params))

            # Daily trend
            daily_trend = execute_query(f"""
                SELECT
                    DATE(created_at) as date,
                    COUNT(*) as count,
                    SUM(severity = 'critical') as critical,
                    SUM(severity = 'high') as high
                FROM anomaly_alerts
                {where_clause}
                GROUP BY date
                ORDER BY date
            """, tuple(params))

            # Recent alerts
            recent = execute_query(f"""
                SELECT
                    a.*,
                    COALESCE(d.name, d.sys_name, d.ip_address) as device_name
                FROM anomaly_alerts a
                LEFT JOIN devices d ON a.device_id = d.id
                {where_clause}
                ORDER BY a.created_at DESC
                LIMIT 100
            """, tuple(params))

            return {
                'period_days': days,
                'severity_filter': severity,
                'generated_at': datetime.now().isoformat(),
                'by_type': [dict(t) for t in by_type] if by_type else [],
                'by_severity': [dict(s) for s in by_severity] if by_severity else [],
                'top_devices': [dict(d) for d in top_devices] if top_devices else [],
                'daily_trend': [dict(t) for t in daily_trend] if daily_trend else [],
                'recent_alerts': [dict(a) for a in recent] if recent else []
            }
        except Exception as e:
            return {'error': str(e)}

    def get_traffic_report(self, days: int = 7) -> Dict:
        """Get traffic analysis report"""
        try:
            # NetFlow summary
            netflow = execute_query("""
                SELECT
                    SUM(total_bytes) as total_bytes,
                    SUM(total_packets) as total_packets,
                    SUM(flow_count) as total_flows,
                    COUNT(DISTINCT source_ip) as unique_sources,
                    COUNT(DISTINCT dest_ip) as unique_destinations
                FROM netflow_summary
                WHERE ts >= DATE_SUB(NOW(), INTERVAL %s DAY)
            """, (days,))

            # Top talkers (source)
            top_sources = execute_query("""
                SELECT
                    source_ip,
                    SUM(total_bytes) as bytes,
                    SUM(total_packets) as packets
                FROM netflow_summary
                WHERE ts >= DATE_SUB(NOW(), INTERVAL %s DAY)
                GROUP BY source_ip
                ORDER BY bytes DESC
                LIMIT 20
            """, (days,))

            # Top destinations
            top_dests = execute_query("""
                SELECT
                    dest_ip,
                    SUM(total_bytes) as bytes,
                    SUM(total_packets) as packets
                FROM netflow_summary
                WHERE ts >= DATE_SUB(NOW(), INTERVAL %s DAY)
                GROUP BY dest_ip
                ORDER BY bytes DESC
                LIMIT 20
            """, (days,))

            # Protocol distribution
            protocols = execute_query("""
                SELECT
                    protocol,
                    SUM(total_bytes) as bytes,
                    SUM(flow_count) as flows
                FROM netflow_summary
                WHERE ts >= DATE_SUB(NOW(), INTERVAL %s DAY)
                GROUP BY protocol
                ORDER BY bytes DESC
            """, (days,))

            # Hourly traffic
            hourly = execute_query("""
                SELECT
                    DATE_FORMAT(ts, '%%Y-%%m-%%d %%H:00') as hour,
                    SUM(total_bytes) as bytes,
                    SUM(total_packets) as packets
                FROM netflow_summary
                WHERE ts >= DATE_SUB(NOW(), INTERVAL %s DAY)
                GROUP BY hour
                ORDER BY hour
            """, (days,))

            return {
                'period_days': days,
                'generated_at': datetime.now().isoformat(),
                'summary': dict(netflow[0]) if netflow else {},
                'top_sources': [dict(s) for s in top_sources] if top_sources else [],
                'top_destinations': [dict(d) for d in top_dests] if top_dests else [],
                'protocols': [dict(p) for p in protocols] if protocols else [],
                'hourly_traffic': [dict(h) for h in hourly] if hourly else []
            }
        except Exception as e:
            return {'error': str(e)}

    def export_to_json(self, data: Dict, filename: str) -> str:
        """Export report to JSON"""
        filepath = os.path.join(self.output_dir, f"{filename}.json")
        with open(filepath, 'w') as f:
            json.dump(data, f, indent=2, default=str)
        return filepath

    def export_to_csv(self, data: List[Dict], filename: str) -> str:
        """Export list data to CSV"""
        if not data:
            return ""

        filepath = os.path.join(self.output_dir, f"{filename}.csv")
        with open(filepath, 'w', newline='', encoding='utf-8') as f:
            writer = csv.DictWriter(f, fieldnames=data[0].keys())
            writer.writeheader()
            writer.writerows(data)
        return filepath

    def export_to_html(self, data: Dict, title: str, filename: str) -> str:
        """Export report to HTML"""
        html = f"""<!DOCTYPE html>
<html>
<head>
    <title>{title}</title>
    <style>
        body {{ font-family: Arial, sans-serif; margin: 20px; }}
        h1 {{ color: #333; }}
        h2 {{ color: #666; border-bottom: 1px solid #ddd; padding-bottom: 5px; }}
        table {{ border-collapse: collapse; width: 100%; margin: 10px 0; }}
        th, td {{ border: 1px solid #ddd; padding: 8px; text-align: left; }}
        th {{ background-color: #4a90d9; color: white; }}
        tr:nth-child(even) {{ background-color: #f2f2f2; }}
        .stat-box {{ display: inline-block; padding: 15px; margin: 10px; background: #f5f5f5; border-radius: 5px; }}
        .stat-value {{ font-size: 24px; font-weight: bold; color: #333; }}
        .stat-label {{ color: #666; }}
        .critical {{ color: #dc3545; }}
        .high {{ color: #fd7e14; }}
        .medium {{ color: #ffc107; }}
        .low {{ color: #17a2b8; }}
    </style>
</head>
<body>
    <h1>{title}</h1>
    <p>Generated: {data.get('generated_at', datetime.now().isoformat())}</p>
    <p>Period: Last {data.get('period_days', 7)} days</p>
"""

        # Add content based on report type
        if 'devices' in data:
            # Network summary
            devices = data.get('devices', {})
            alerts = data.get('alerts', {})
            metrics = data.get('metrics', {})

            html += """
    <h2>Device Status</h2>
    <div class="stat-box"><div class="stat-value">{}</div><div class="stat-label">Total Devices</div></div>
    <div class="stat-box"><div class="stat-value" style="color:green">{}</div><div class="stat-label">Online</div></div>
    <div class="stat-box"><div class="stat-value" style="color:red">{}</div><div class="stat-label">Offline</div></div>
""".format(devices.get('total', 0), devices.get('online', 0), devices.get('offline', 0))

            html += """
    <h2>Alert Summary</h2>
    <div class="stat-box"><div class="stat-value critical">{}</div><div class="stat-label">Critical</div></div>
    <div class="stat-box"><div class="stat-value high">{}</div><div class="stat-label">High</div></div>
    <div class="stat-box"><div class="stat-value medium">{}</div><div class="stat-label">Medium</div></div>
    <div class="stat-box"><div class="stat-value">{}</div><div class="stat-label">Open Alerts</div></div>
""".format(alerts.get('critical', 0), alerts.get('high', 0), alerts.get('medium', 0), alerts.get('open_alerts', 0))

            html += """
    <h2>Performance Metrics</h2>
    <div class="stat-box"><div class="stat-value">{:.1f}%</div><div class="stat-label">Avg CPU</div></div>
    <div class="stat-box"><div class="stat-value">{:.1f}%</div><div class="stat-label">Max CPU</div></div>
    <div class="stat-box"><div class="stat-value">{:.1f}%</div><div class="stat-label">Avg RAM</div></div>
""".format(
                float(metrics.get('avg_cpu') or 0),
                float(metrics.get('max_cpu') or 0),
                float(metrics.get('avg_ram') or 0)
            )

        elif 'recent_alerts' in data:
            # Alert report
            html += "<h2>Recent Alerts</h2><table><tr><th>Time</th><th>Device</th><th>Type</th><th>Severity</th><th>Description</th></tr>"
            for alert in data.get('recent_alerts', [])[:50]:
                sev_class = alert.get('severity', 'medium')
                html += f"<tr><td>{alert.get('created_at', '')}</td><td>{alert.get('device_name', '')}</td><td>{alert.get('alert_type', '')}</td><td class='{sev_class}'>{alert.get('severity', '').upper()}</td><td>{alert.get('description', '')}</td></tr>"
            html += "</table>"

        html += """
</body>
</html>"""

        filepath = os.path.join(self.output_dir, f"{filename}.html")
        with open(filepath, 'w', encoding='utf-8') as f:
            f.write(html)
        return filepath

    def generate_executive_summary(self, days: int = 7) -> Dict:
        """Generate executive summary report"""
        summary = self.get_network_summary(days)
        alert_report = self.get_alert_report(days)
        traffic_report = self.get_traffic_report(days)

        # Calculate health score (0-100)
        devices = summary.get('devices', {})
        alerts = summary.get('alerts', {})

        total_devices = int(devices.get('total') or 1)
        online_devices = int(devices.get('online') or 0)
        critical_alerts = int(alerts.get('critical') or 0)
        high_alerts = int(alerts.get('high') or 0)

        availability = (online_devices / total_devices) * 100 if total_devices > 0 else 0
        alert_penalty = min(30, (critical_alerts * 10 + high_alerts * 5))
        health_score = max(0, min(100, availability - alert_penalty))

        return {
            'title': 'Network Health Executive Summary',
            'period_days': days,
            'generated_at': datetime.now().isoformat(),
            'health_score': health_score,
            'availability': availability,
            'summary': summary,
            'alert_analysis': {
                'total': len(alert_report.get('recent_alerts', [])),
                'by_severity': alert_report.get('by_severity', []),
                'top_affected_devices': alert_report.get('top_devices', [])[:5]
            },
            'traffic_summary': traffic_report.get('summary', {}),
            'recommendations': self._generate_recommendations(summary, alert_report)
        }

    def _generate_recommendations(self, summary: Dict, alert_report: Dict) -> List[str]:
        """Generate actionable recommendations"""
        recommendations = []

        devices = summary.get('devices', {})
        alerts = summary.get('alerts', {})
        metrics = summary.get('metrics', {})

        # Check offline devices
        offline = int(devices.get('offline') or 0)
        if offline > 0:
            recommendations.append(f"Investigate {offline} offline device(s) - check connectivity and power status")

        # Check pending devices
        pending = int(devices.get('pending') or 0)
        if pending > 0:
            recommendations.append(f"Verify {pending} pending device(s) to enable monitoring")

        # Check critical alerts
        critical = int(alerts.get('critical') or 0)
        if critical > 0:
            recommendations.append(f"Address {critical} critical alert(s) immediately")

        # Check high CPU
        max_cpu = float(metrics.get('max_cpu') or 0)
        if max_cpu > 90:
            recommendations.append("Review devices with high CPU usage - consider load balancing or upgrades")

        # Check high RAM
        max_ram = float(metrics.get('max_ram') or 0)
        if max_ram > 95:
            recommendations.append("Address memory pressure on devices approaching 100% usage")

        # Check errors
        total_errors = int(metrics.get('total_errors') or 0)
        if total_errors > 100:
            recommendations.append(f"Investigate {total_errors} interface errors - possible cable or hardware issues")

        if not recommendations:
            recommendations.append("Network health is good - continue regular monitoring")

        return recommendations


def main():
    """Run report generator"""
    import argparse

    parser = argparse.ArgumentParser(description='Generate network monitoring reports')
    parser.add_argument('--type', choices=['summary', 'device', 'alerts', 'traffic', 'executive'],
                       default='summary', help='Report type')
    parser.add_argument('--days', type=int, default=7, help='Report period in days')
    parser.add_argument('--device-id', type=int, help='Device ID for device report')
    parser.add_argument('--format', choices=['json', 'csv', 'html'], default='json', help='Output format')
    parser.add_argument('--output', help='Output filename (without extension)')

    args = parser.parse_args()

    generator = ReportGenerator()

    print("=" * 50)
    print("Smart Network Monitor - Report Generator")
    print("=" * 50)

    # Generate report
    if args.type == 'summary':
        data = generator.get_network_summary(args.days)
        title = 'Network Summary Report'
    elif args.type == 'device':
        if not args.device_id:
            print("Error: --device-id required for device report")
            return
        data = generator.get_device_report(args.device_id, args.days)
        title = f'Device Report - ID {args.device_id}'
    elif args.type == 'alerts':
        data = generator.get_alert_report(args.days)
        title = 'Alert Analysis Report'
    elif args.type == 'traffic':
        data = generator.get_traffic_report(args.days)
        title = 'Traffic Analysis Report'
    elif args.type == 'executive':
        data = generator.generate_executive_summary(args.days)
        title = 'Executive Summary'

    # Export
    filename = args.output or f"report_{args.type}_{datetime.now().strftime('%Y%m%d_%H%M%S')}"

    if args.format == 'json':
        filepath = generator.export_to_json(data, filename)
    elif args.format == 'html':
        filepath = generator.export_to_html(data, title, filename)
    elif args.format == 'csv':
        # CSV works best with list data
        if 'recent_alerts' in data:
            filepath = generator.export_to_csv(data['recent_alerts'], filename)
        else:
            filepath = generator.export_to_json(data, filename)
            print("Note: JSON format used (CSV requires list data)")

    print(f"\nReport generated: {filepath}")
    print(f"Type: {args.type}")
    print(f"Period: {args.days} days")


if __name__ == "__main__":
    main()
