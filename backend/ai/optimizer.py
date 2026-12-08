"""
Performance Optimization Engine
Analyzes network metrics and provides optimization recommendations
Adapts to changing network conditions
"""

import os
import sys
import json
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Tuple
from dataclasses import dataclass, asdict
from enum import Enum
import numpy as np
from dotenv import load_dotenv

# Add parent directory to path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
from db.database import execute_query

load_dotenv(os.path.join(os.path.dirname(__file__), '..', '.env'))


class RecommendationType(Enum):
    BANDWIDTH = "bandwidth"
    CPU = "cpu"
    MEMORY = "memory"
    INTERFACE = "interface"
    TRAFFIC = "traffic"
    SECURITY = "security"
    CONFIGURATION = "configuration"
    CAPACITY = "capacity"


class Priority(Enum):
    CRITICAL = "critical"
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"
    INFO = "info"


@dataclass
class Recommendation:
    device_id: int
    device_name: str
    type: RecommendationType
    priority: Priority
    title: str
    description: str
    impact: str
    action: str
    metrics: Dict
    created_at: datetime


class PerformanceOptimizer:
    """Analyzes network performance and generates optimization recommendations"""

    def __init__(self):
        self._ensure_tables()

        # Thresholds (configurable)
        self.cpu_warning = float(os.getenv('OPT_CPU_WARNING', '70'))
        self.cpu_critical = float(os.getenv('OPT_CPU_CRITICAL', '90'))
        self.ram_warning = float(os.getenv('OPT_RAM_WARNING', '80'))
        self.ram_critical = float(os.getenv('OPT_RAM_CRITICAL', '95'))
        self.error_rate_warning = float(os.getenv('OPT_ERROR_RATE_WARNING', '1'))
        self.error_rate_critical = float(os.getenv('OPT_ERROR_RATE_CRITICAL', '5'))
        self.utilization_warning = float(os.getenv('OPT_UTIL_WARNING', '70'))
        self.utilization_critical = float(os.getenv('OPT_UTIL_CRITICAL', '90'))

    def _ensure_tables(self):
        """Create optimization tables if not exist"""
        try:
            execute_query("""
                CREATE TABLE IF NOT EXISTS optimization_recommendations (
                    id INT AUTO_INCREMENT PRIMARY KEY,
                    device_id INT,
                    type VARCHAR(50),
                    priority VARCHAR(20),
                    title VARCHAR(255),
                    description TEXT,
                    impact TEXT,
                    action TEXT,
                    metrics JSON,
                    status ENUM('new', 'acknowledged', 'implemented', 'dismissed') DEFAULT 'new',
                    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                    updated_at DATETIME DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
                    INDEX idx_device (device_id),
                    INDEX idx_status (status),
                    INDEX idx_priority (priority)
                )
            """, fetch=False)

            execute_query("""
                CREATE TABLE IF NOT EXISTS performance_baselines (
                    id INT AUTO_INCREMENT PRIMARY KEY,
                    device_id INT UNIQUE,
                    avg_cpu FLOAT,
                    std_cpu FLOAT,
                    avg_ram FLOAT,
                    std_ram FLOAT,
                    avg_traffic_in BIGINT,
                    std_traffic_in BIGINT,
                    avg_traffic_out BIGINT,
                    std_traffic_out BIGINT,
                    avg_errors FLOAT,
                    samples INT,
                    updated_at DATETIME DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
                    INDEX idx_device (device_id)
                )
            """, fetch=False)
        except Exception as e:
            print(f"Warning: Could not create tables: {e}")

    def get_device_metrics(self, device_id: int, hours: int = 24) -> Dict:
        """Get device metrics for analysis"""
        try:
            metrics = execute_query("""
                SELECT
                    AVG(cpu_usage) as avg_cpu,
                    MAX(cpu_usage) as max_cpu,
                    MIN(cpu_usage) as min_cpu,
                    STDDEV(cpu_usage) as std_cpu,
                    AVG(ram_usage) as avg_ram,
                    MAX(ram_usage) as max_ram,
                    AVG(traffic_in) as avg_traffic_in,
                    MAX(traffic_in) as max_traffic_in,
                    AVG(traffic_out) as avg_traffic_out,
                    MAX(traffic_out) as max_traffic_out,
                    AVG(errors_in + errors_out) as avg_errors,
                    SUM(errors_in + errors_out) as total_errors,
                    AVG(discards_in + discards_out) as avg_discards,
                    COUNT(*) as samples
                FROM snmp_metrics
                WHERE device_id = %s
                AND ts >= DATE_SUB(NOW(), INTERVAL %s HOUR)
            """, (device_id, hours))

            return dict(metrics[0]) if metrics else {}
        except Exception as e:
            print(f"Error getting metrics: {e}")
            return {}

    def get_baseline(self, device_id: int) -> Optional[Dict]:
        """Get or calculate performance baseline for device"""
        try:
            baseline = execute_query(
                "SELECT * FROM performance_baselines WHERE device_id = %s",
                (device_id,)
            )

            if baseline:
                return dict(baseline[0])

            # Calculate new baseline from last 7 days
            return self.calculate_baseline(device_id)
        except:
            return None

    def calculate_baseline(self, device_id: int, days: int = 7) -> Optional[Dict]:
        """Calculate performance baseline from historical data"""
        try:
            metrics = execute_query("""
                SELECT
                    AVG(cpu_usage) as avg_cpu,
                    STDDEV(cpu_usage) as std_cpu,
                    AVG(ram_usage) as avg_ram,
                    STDDEV(ram_usage) as std_ram,
                    AVG(traffic_in) as avg_traffic_in,
                    STDDEV(traffic_in) as std_traffic_in,
                    AVG(traffic_out) as avg_traffic_out,
                    STDDEV(traffic_out) as std_traffic_out,
                    AVG(errors_in + errors_out) as avg_errors,
                    COUNT(*) as samples
                FROM snmp_metrics
                WHERE device_id = %s
                AND ts >= DATE_SUB(NOW(), INTERVAL %s DAY)
            """, (device_id, days))

            if not metrics or not metrics[0]['samples']:
                return None

            baseline = dict(metrics[0])

            # Save baseline
            execute_query("""
                INSERT INTO performance_baselines
                (device_id, avg_cpu, std_cpu, avg_ram, std_ram,
                 avg_traffic_in, std_traffic_in, avg_traffic_out, std_traffic_out,
                 avg_errors, samples)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                ON DUPLICATE KEY UPDATE
                avg_cpu = VALUES(avg_cpu), std_cpu = VALUES(std_cpu),
                avg_ram = VALUES(avg_ram), std_ram = VALUES(std_ram),
                avg_traffic_in = VALUES(avg_traffic_in), std_traffic_in = VALUES(std_traffic_in),
                avg_traffic_out = VALUES(avg_traffic_out), std_traffic_out = VALUES(std_traffic_out),
                avg_errors = VALUES(avg_errors), samples = VALUES(samples)
            """, (
                device_id,
                baseline['avg_cpu'], baseline['std_cpu'],
                baseline['avg_ram'], baseline['std_ram'],
                baseline['avg_traffic_in'], baseline['std_traffic_in'],
                baseline['avg_traffic_out'], baseline['std_traffic_out'],
                baseline['avg_errors'], baseline['samples']
            ), fetch=False)

            return baseline
        except Exception as e:
            print(f"Error calculating baseline: {e}")
            return None

    def analyze_device(self, device_id: int, device_name: str) -> List[Recommendation]:
        """Analyze a device and generate recommendations"""
        recommendations = []

        # Get current metrics and baseline
        metrics = self.get_device_metrics(device_id, hours=1)
        baseline = self.get_baseline(device_id)

        if not metrics or not metrics.get('samples'):
            return recommendations

        # CPU Analysis
        cpu_recs = self._analyze_cpu(device_id, device_name, metrics, baseline)
        recommendations.extend(cpu_recs)

        # Memory Analysis
        ram_recs = self._analyze_memory(device_id, device_name, metrics, baseline)
        recommendations.extend(ram_recs)

        # Interface/Traffic Analysis
        traffic_recs = self._analyze_traffic(device_id, device_name, metrics, baseline)
        recommendations.extend(traffic_recs)

        # Error Analysis
        error_recs = self._analyze_errors(device_id, device_name, metrics, baseline)
        recommendations.extend(error_recs)

        return recommendations

    def _analyze_cpu(self, device_id: int, device_name: str, metrics: Dict, baseline: Optional[Dict]) -> List[Recommendation]:
        """Analyze CPU usage"""
        recommendations = []
        avg_cpu = float(metrics.get('avg_cpu') or 0)
        max_cpu = float(metrics.get('max_cpu') or 0)

        if max_cpu >= self.cpu_critical:
            recommendations.append(Recommendation(
                device_id=device_id,
                device_name=device_name,
                type=RecommendationType.CPU,
                priority=Priority.CRITICAL,
                title="Critical CPU Usage Detected",
                description=f"CPU usage reached {max_cpu:.1f}% (critical threshold: {self.cpu_critical}%)",
                impact="High CPU can cause packet drops, increased latency, and service degradation",
                action="1. Identify top processes consuming CPU\n2. Consider load balancing or upgrading hardware\n3. Review and optimize running services\n4. Check for loops or broadcast storms",
                metrics={'avg_cpu': avg_cpu, 'max_cpu': max_cpu, 'threshold': self.cpu_critical},
                created_at=datetime.now()
            ))
        elif avg_cpu >= self.cpu_warning:
            recommendations.append(Recommendation(
                device_id=device_id,
                device_name=device_name,
                type=RecommendationType.CPU,
                priority=Priority.MEDIUM,
                title="Elevated CPU Usage",
                description=f"Average CPU usage is {avg_cpu:.1f}% (warning threshold: {self.cpu_warning}%)",
                impact="Sustained high CPU may lead to performance issues during peak times",
                action="1. Monitor for patterns (time of day, specific traffic)\n2. Plan for capacity upgrade if trend continues\n3. Review QoS policies to prioritize critical traffic",
                metrics={'avg_cpu': avg_cpu, 'max_cpu': max_cpu, 'threshold': self.cpu_warning},
                created_at=datetime.now()
            ))

        # Baseline deviation check
        if baseline and baseline.get('avg_cpu') and baseline.get('std_cpu'):
            expected = float(baseline['avg_cpu'])
            std = float(baseline['std_cpu']) or 1
            if avg_cpu > expected + (2 * std):
                recommendations.append(Recommendation(
                    device_id=device_id,
                    device_name=device_name,
                    type=RecommendationType.CPU,
                    priority=Priority.HIGH,
                    title="CPU Usage Above Normal Baseline",
                    description=f"Current CPU ({avg_cpu:.1f}%) is significantly higher than baseline ({expected:.1f}% ± {std:.1f}%)",
                    impact="Deviation from baseline may indicate new processes, attacks, or configuration changes",
                    action="1. Compare current vs historical process lists\n2. Check for new services or scheduled tasks\n3. Review recent configuration changes",
                    metrics={'current': avg_cpu, 'baseline': expected, 'std': std},
                    created_at=datetime.now()
                ))

        return recommendations

    def _analyze_memory(self, device_id: int, device_name: str, metrics: Dict, baseline: Optional[Dict]) -> List[Recommendation]:
        """Analyze memory usage"""
        recommendations = []
        avg_ram = float(metrics.get('avg_ram') or 0)
        max_ram = float(metrics.get('max_ram') or 0)

        if max_ram >= self.ram_critical:
            recommendations.append(Recommendation(
                device_id=device_id,
                device_name=device_name,
                type=RecommendationType.MEMORY,
                priority=Priority.CRITICAL,
                title="Critical Memory Usage",
                description=f"Memory usage reached {max_ram:.1f}% (critical threshold: {self.ram_critical}%)",
                impact="Memory exhaustion can cause device crashes, service failures, and data loss",
                action="1. Identify memory-intensive processes\n2. Clear caches and temporary buffers\n3. Review and reduce routing table size if applicable\n4. Plan hardware upgrade",
                metrics={'avg_ram': avg_ram, 'max_ram': max_ram, 'threshold': self.ram_critical},
                created_at=datetime.now()
            ))
        elif avg_ram >= self.ram_warning:
            recommendations.append(Recommendation(
                device_id=device_id,
                device_name=device_name,
                type=RecommendationType.MEMORY,
                priority=Priority.MEDIUM,
                title="High Memory Usage",
                description=f"Average memory usage is {avg_ram:.1f}% (warning threshold: {self.ram_warning}%)",
                impact="High memory usage reduces available buffer space for traffic bursts",
                action="1. Review running services and disable unnecessary ones\n2. Check for memory leaks in applications\n3. Consider memory upgrade",
                metrics={'avg_ram': avg_ram, 'max_ram': max_ram, 'threshold': self.ram_warning},
                created_at=datetime.now()
            ))

        return recommendations

    def _analyze_traffic(self, device_id: int, device_name: str, metrics: Dict, baseline: Optional[Dict]) -> List[Recommendation]:
        """Analyze traffic patterns"""
        recommendations = []

        if not baseline or not baseline.get('avg_traffic_in'):
            return recommendations

        avg_in = float(metrics.get('avg_traffic_in') or 0)
        avg_out = float(metrics.get('avg_traffic_out') or 0)
        baseline_in = float(baseline.get('avg_traffic_in') or 1)
        baseline_out = float(baseline.get('avg_traffic_out') or 1)

        # Check for traffic spikes
        if avg_in > baseline_in * 3:  # 3x baseline
            recommendations.append(Recommendation(
                device_id=device_id,
                device_name=device_name,
                type=RecommendationType.TRAFFIC,
                priority=Priority.HIGH,
                title="Unusual Inbound Traffic Spike",
                description=f"Inbound traffic is {avg_in/baseline_in:.1f}x higher than baseline",
                impact="Traffic spikes can indicate DDoS attacks, broadcast storms, or application issues",
                action="1. Identify traffic sources using NetFlow data\n2. Check for port scans or attack patterns\n3. Review firewall logs\n4. Consider rate limiting if needed",
                metrics={'current': avg_in, 'baseline': baseline_in, 'ratio': avg_in/baseline_in},
                created_at=datetime.now()
            ))

        if avg_out > baseline_out * 3:
            recommendations.append(Recommendation(
                device_id=device_id,
                device_name=device_name,
                type=RecommendationType.TRAFFIC,
                priority=Priority.HIGH,
                title="Unusual Outbound Traffic Spike",
                description=f"Outbound traffic is {avg_out/baseline_out:.1f}x higher than baseline",
                impact="Outbound spikes may indicate data exfiltration, malware, or misconfiguration",
                action="1. Identify destination IPs from NetFlow\n2. Check for compromised hosts\n3. Review application logs\n4. Inspect large file transfers",
                metrics={'current': avg_out, 'baseline': baseline_out, 'ratio': avg_out/baseline_out},
                created_at=datetime.now()
            ))

        return recommendations

    def _analyze_errors(self, device_id: int, device_name: str, metrics: Dict, baseline: Optional[Dict]) -> List[Recommendation]:
        """Analyze interface errors"""
        recommendations = []
        avg_errors = float(metrics.get('avg_errors') or 0)
        total_errors = int(metrics.get('total_errors') or 0)

        if avg_errors >= self.error_rate_critical:
            recommendations.append(Recommendation(
                device_id=device_id,
                device_name=device_name,
                type=RecommendationType.INTERFACE,
                priority=Priority.CRITICAL,
                title="High Interface Error Rate",
                description=f"Average error rate: {avg_errors:.2f}/min (critical: {self.error_rate_critical}/min)",
                impact="High errors indicate physical layer problems causing packet loss",
                action="1. Check cable connections and replace if damaged\n2. Verify duplex settings match on both ends\n3. Check for EMI interference\n4. Test with different port/cable",
                metrics={'avg_errors': avg_errors, 'total_errors': total_errors},
                created_at=datetime.now()
            ))
        elif avg_errors >= self.error_rate_warning:
            recommendations.append(Recommendation(
                device_id=device_id,
                device_name=device_name,
                type=RecommendationType.INTERFACE,
                priority=Priority.MEDIUM,
                title="Interface Errors Detected",
                description=f"Error rate: {avg_errors:.2f}/min (warning: {self.error_rate_warning}/min)",
                impact="Errors cause retransmissions and reduced effective bandwidth",
                action="1. Monitor error trends\n2. Schedule maintenance window to check physical connections\n3. Review interface statistics for specific error types",
                metrics={'avg_errors': avg_errors, 'total_errors': total_errors},
                created_at=datetime.now()
            ))

        return recommendations

    def save_recommendation(self, rec: Recommendation) -> int:
        """Save recommendation to database"""
        try:
            execute_query("""
                INSERT INTO optimization_recommendations
                (device_id, type, priority, title, description, impact, action, metrics)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
            """, (
                rec.device_id,
                rec.type.value,
                rec.priority.value,
                rec.title,
                rec.description,
                rec.impact,
                rec.action,
                json.dumps(rec.metrics, default=str)
            ), fetch=False)

            result = execute_query("SELECT LAST_INSERT_ID() as id")
            return result[0]['id'] if result else 0
        except Exception as e:
            print(f"Error saving recommendation: {e}")
            return 0

    def analyze_all_devices(self) -> List[Recommendation]:
        """Analyze all online devices"""
        devices = execute_query("""
            SELECT id, COALESCE(name, sys_name, ip_address) as name
            FROM devices
            WHERE status IN ('online', 'verified')
        """)

        all_recommendations = []

        for device in devices or []:
            device_recs = self.analyze_device(device['id'], device['name'])

            for rec in device_recs:
                rec_id = self.save_recommendation(rec)
                if rec_id:
                    print(f"  [{rec.priority.value.upper()}] {rec.device_name}: {rec.title}")

            all_recommendations.extend(device_recs)

        return all_recommendations

    def get_recommendations(self, status: str = 'new', limit: int = 50) -> List[Dict]:
        """Get recommendations from database"""
        try:
            recs = execute_query("""
                SELECT r.*, d.ip_address, COALESCE(d.name, d.sys_name, d.ip_address) as device_name
                FROM optimization_recommendations r
                LEFT JOIN devices d ON r.device_id = d.id
                WHERE r.status = %s
                ORDER BY
                    FIELD(r.priority, 'critical', 'high', 'medium', 'low', 'info'),
                    r.created_at DESC
                LIMIT %s
            """, (status, limit))

            return [dict(r) for r in recs] if recs else []
        except:
            return []

    def update_recommendation_status(self, rec_id: int, status: str) -> bool:
        """Update recommendation status"""
        try:
            execute_query(
                "UPDATE optimization_recommendations SET status = %s WHERE id = %s",
                (status, rec_id),
                fetch=False
            )
            return True
        except:
            return False


def main():
    """Run optimizer"""
    print("=" * 50)
    print("Smart Network Monitor - Performance Optimizer")
    print("=" * 50)

    optimizer = PerformanceOptimizer()

    if '--analyze' in sys.argv:
        print("\nAnalyzing all devices...")
        recommendations = optimizer.analyze_all_devices()
        print(f"\nGenerated {len(recommendations)} recommendations")

    elif '--list' in sys.argv:
        print("\nCurrent recommendations:")
        recs = optimizer.get_recommendations('new', 20)
        for rec in recs:
            print(f"\n[{rec['priority'].upper()}] {rec['device_name']}")
            print(f"  {rec['title']}")
            print(f"  {rec['description']}")

    elif '--baselines' in sys.argv:
        print("\nRecalculating baselines for all devices...")
        devices = execute_query("SELECT id FROM devices WHERE status IN ('online', 'verified')")
        for device in devices or []:
            baseline = optimizer.calculate_baseline(device['id'])
            if baseline:
                print(f"  Device {device['id']}: CPU={baseline.get('avg_cpu', 0):.1f}%, RAM={baseline.get('avg_ram', 0):.1f}%")

    else:
        print("\nUsage:")
        print("  python optimizer.py --analyze     Analyze all devices")
        print("  python optimizer.py --list        List current recommendations")
        print("  python optimizer.py --baselines   Recalculate baselines")


if __name__ == "__main__":
    main()
