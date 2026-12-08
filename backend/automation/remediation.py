"""
Auto-Remediation Engine - Automated responses to network alerts
Implements intelligent decision-making for network configuration and healing
"""

import os
import sys
import json
import subprocess
import time
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Tuple
from dataclasses import dataclass
from enum import Enum
from dotenv import load_dotenv

# Add parent directory to path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
from db.database import execute_query

load_dotenv(os.path.join(os.path.dirname(__file__), '..', '.env'))


class ActionType(Enum):
    """Types of remediation actions"""
    RESTART_SERVICE = "restart_service"
    DISABLE_INTERFACE = "disable_interface"
    ENABLE_INTERFACE = "enable_interface"
    RATE_LIMIT = "rate_limit"
    BLOCK_IP = "block_ip"
    CLEAR_ARP = "clear_arp"
    SNMP_SET = "snmp_set"
    REBOOT_DEVICE = "reboot_device"
    NOTIFY_ADMIN = "notify_admin"
    LOG_ONLY = "log_only"
    CUSTOM_SCRIPT = "custom_script"


@dataclass
class RemediationRule:
    """Defines a remediation rule"""
    name: str
    alert_type: str
    severity: List[str]
    action: ActionType
    action_params: Dict
    cooldown_minutes: int = 30
    enabled: bool = True
    requires_approval: bool = False


class RemediationEngine:
    """Main auto-remediation engine"""

    def __init__(self):
        self.enabled = os.getenv('REMEDIATION_ENABLED', 'false').lower() == 'true'
        self.dry_run = os.getenv('REMEDIATION_DRY_RUN', 'true').lower() == 'true'
        self.rules = self._load_rules()
        self._ensure_tables()

    def _ensure_tables(self):
        """Create remediation tracking tables if not exist"""
        try:
            execute_query("""
                CREATE TABLE IF NOT EXISTS remediation_actions (
                    id INT AUTO_INCREMENT PRIMARY KEY,
                    alert_id INT,
                    device_id INT,
                    rule_name VARCHAR(100),
                    action_type VARCHAR(50),
                    action_params TEXT,
                    status ENUM('pending', 'approved', 'executed', 'failed', 'skipped') DEFAULT 'pending',
                    result TEXT,
                    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                    executed_at DATETIME,
                    executed_by VARCHAR(100),
                    INDEX idx_alert (alert_id),
                    INDEX idx_device (device_id),
                    INDEX idx_status (status)
                )
            """, fetch=False)

            execute_query("""
                CREATE TABLE IF NOT EXISTS remediation_rules (
                    id INT AUTO_INCREMENT PRIMARY KEY,
                    name VARCHAR(100) UNIQUE,
                    alert_type VARCHAR(50),
                    severity VARCHAR(100),
                    action_type VARCHAR(50),
                    action_params TEXT,
                    cooldown_minutes INT DEFAULT 30,
                    enabled TINYINT DEFAULT 1,
                    requires_approval TINYINT DEFAULT 0,
                    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                    updated_at DATETIME DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP
                )
            """, fetch=False)
        except Exception as e:
            print(f"Warning: Could not create tables: {e}")

    def _load_rules(self) -> List[RemediationRule]:
        """Load remediation rules from database or defaults"""
        rules = []

        # Try loading from database
        try:
            db_rules = execute_query("SELECT * FROM remediation_rules WHERE enabled = 1")
            if db_rules:
                for r in db_rules:
                    rules.append(RemediationRule(
                        name=r['name'],
                        alert_type=r['alert_type'],
                        severity=r['severity'].split(','),
                        action=ActionType(r['action_type']),
                        action_params=json.loads(r['action_params'] or '{}'),
                        cooldown_minutes=r['cooldown_minutes'],
                        enabled=bool(r['enabled']),
                        requires_approval=bool(r['requires_approval'])
                    ))
                return rules
        except Exception as e:
            print(f"Warning: Could not load rules from DB: {e}")

        # Default rules
        return [
            RemediationRule(
                name="high_cpu_alert",
                alert_type="performance_cpu",
                severity=["critical", "high"],
                action=ActionType.NOTIFY_ADMIN,
                action_params={"message": "High CPU detected, monitoring closely"},
                cooldown_minutes=15
            ),
            RemediationRule(
                name="auth_failure_block",
                alert_type="security_auth",
                severity=["critical"],
                action=ActionType.LOG_ONLY,
                action_params={"message": "Multiple auth failures detected"},
                cooldown_minutes=5
            ),
            RemediationRule(
                name="link_down_notify",
                alert_type="link_event",
                severity=["critical", "high"],
                action=ActionType.NOTIFY_ADMIN,
                action_params={"message": "Link down event detected"},
                cooldown_minutes=10
            ),
            RemediationRule(
                name="traffic_anomaly",
                alert_type="traffic_anomaly",
                severity=["critical", "high"],
                action=ActionType.LOG_ONLY,
                action_params={"message": "Unusual traffic pattern detected"},
                cooldown_minutes=30
            ),
            RemediationRule(
                name="device_offline",
                alert_type="device_offline",
                severity=["critical"],
                action=ActionType.NOTIFY_ADMIN,
                action_params={"message": "Device went offline"},
                cooldown_minutes=5,
                requires_approval=False
            )
        ]

    def find_matching_rule(self, alert: Dict) -> Optional[RemediationRule]:
        """Find a rule that matches the alert"""
        for rule in self.rules:
            if not rule.enabled:
                continue

            # Match alert type
            if rule.alert_type != '*' and rule.alert_type != alert.get('alert_type'):
                continue

            # Match severity
            if alert.get('severity', '').lower() not in [s.lower() for s in rule.severity]:
                continue

            return rule

        return None

    def check_cooldown(self, device_id: int, rule_name: str, cooldown_minutes: int) -> bool:
        """Check if action is in cooldown period"""
        try:
            result = execute_query("""
                SELECT COUNT(*) as count FROM remediation_actions
                WHERE device_id = %s AND rule_name = %s
                AND status IN ('executed', 'approved')
                AND created_at > DATE_SUB(NOW(), INTERVAL %s MINUTE)
            """, (device_id, rule_name, cooldown_minutes))

            return result[0]['count'] > 0 if result else False
        except:
            return False

    def execute_action(self, action: ActionType, params: Dict, device: Dict, alert: Dict) -> Tuple[bool, str]:
        """Execute a remediation action"""

        if self.dry_run:
            return True, f"[DRY RUN] Would execute {action.value} with params {params}"

        try:
            if action == ActionType.LOG_ONLY:
                return True, f"Logged: {params.get('message', 'No message')}"

            elif action == ActionType.NOTIFY_ADMIN:
                # Trigger notification system
                from notifications.notifier import AlertNotifier
                notifier = AlertNotifier()
                notifier.notify(alert)
                return True, "Admin notified via configured channels"

            elif action == ActionType.SNMP_SET:
                # Execute SNMP SET command
                return self._snmp_set(device, params)

            elif action == ActionType.RESTART_SERVICE:
                return self._restart_service(device, params)

            elif action == ActionType.CUSTOM_SCRIPT:
                return self._run_custom_script(device, params, alert)

            elif action == ActionType.CLEAR_ARP:
                return self._clear_arp_cache(device)

            elif action == ActionType.BLOCK_IP:
                return self._block_ip(params.get('ip_address'), params.get('duration', 3600))

            else:
                return False, f"Action {action.value} not implemented"

        except Exception as e:
            return False, f"Error: {str(e)}"

    def _snmp_set(self, device: Dict, params: Dict) -> Tuple[bool, str]:
        """Execute SNMP SET command"""
        try:
            from pysnmp.hlapi import (
                setCmd, SnmpEngine, CommunityData, UdpTransportTarget,
                ContextData, ObjectType, ObjectIdentity
            )

            oid = params.get('oid')
            value = params.get('value')
            community = device.get('snmp_community', 'private')

            if not oid or value is None:
                return False, "Missing OID or value"

            iterator = setCmd(
                SnmpEngine(),
                CommunityData(community),
                UdpTransportTarget((device['ip_address'], 161)),
                ContextData(),
                ObjectType(ObjectIdentity(oid), value)
            )

            errorIndication, errorStatus, errorIndex, varBinds = next(iterator)

            if errorIndication or errorStatus:
                return False, f"SNMP SET failed: {errorIndication or errorStatus}"

            return True, f"SNMP SET successful: {oid} = {value}"

        except Exception as e:
            return False, f"SNMP SET error: {e}"

    def _restart_service(self, device: Dict, params: Dict) -> Tuple[bool, str]:
        """Restart a service on the device (via SSH or SNMP)"""
        service = params.get('service', '')
        method = params.get('method', 'log')  # ssh, snmp, log

        if method == 'log':
            return True, f"Would restart service '{service}' on {device['ip_address']}"

        # SSH method would require additional implementation
        return False, "SSH restart not implemented - requires SSH credentials"

    def _run_custom_script(self, device: Dict, params: Dict, alert: Dict) -> Tuple[bool, str]:
        """Run a custom remediation script"""
        script_path = params.get('script')
        if not script_path or not os.path.exists(script_path):
            return False, f"Script not found: {script_path}"

        try:
            env = os.environ.copy()
            env['DEVICE_IP'] = device.get('ip_address', '')
            env['DEVICE_NAME'] = device.get('name', '')
            env['ALERT_TYPE'] = alert.get('alert_type', '')
            env['ALERT_SEVERITY'] = alert.get('severity', '')

            result = subprocess.run(
                [script_path],
                capture_output=True,
                text=True,
                timeout=60,
                env=env
            )

            if result.returncode == 0:
                return True, f"Script executed: {result.stdout[:200]}"
            else:
                return False, f"Script failed: {result.stderr[:200]}"

        except Exception as e:
            return False, f"Script error: {e}"

    def _clear_arp_cache(self, device: Dict) -> Tuple[bool, str]:
        """Clear ARP cache entry for device"""
        try:
            ip = device.get('ip_address')
            if not ip:
                return False, "No IP address"

            # Windows command
            subprocess.run(['arp', '-d', ip], capture_output=True)
            return True, f"ARP cache cleared for {ip}"
        except Exception as e:
            return False, f"ARP clear failed: {e}"

    def _block_ip(self, ip: str, duration: int) -> Tuple[bool, str]:
        """Block an IP address (requires firewall access)"""
        # This would typically integrate with firewall API
        return True, f"[SIMULATED] Would block IP {ip} for {duration} seconds"

    def process_alert(self, alert: Dict) -> Optional[Dict]:
        """Process an alert and execute remediation if applicable"""

        if not self.enabled:
            return None

        # Find matching rule
        rule = self.find_matching_rule(alert)
        if not rule:
            return None

        device_id = alert.get('device_id')

        # Check cooldown
        if self.check_cooldown(device_id, rule.name, rule.cooldown_minutes):
            print(f"  Rule '{rule.name}' in cooldown for device {device_id}")
            return None

        # Get device info
        device = execute_query("SELECT * FROM devices WHERE id = %s", (device_id,))
        device = dict(device[0]) if device else {}

        # Check if requires approval
        if rule.requires_approval:
            # Create pending action for approval
            action_id = self._create_pending_action(alert, rule)
            return {
                'status': 'pending_approval',
                'action_id': action_id,
                'rule': rule.name
            }

        # Execute action
        success, result = self.execute_action(rule.action, rule.action_params, device, alert)

        # Log action
        self._log_action(alert, rule, success, result)

        return {
            'status': 'executed' if success else 'failed',
            'rule': rule.name,
            'action': rule.action.value,
            'result': result
        }

    def _create_pending_action(self, alert: Dict, rule: RemediationRule) -> int:
        """Create a pending action for approval"""
        try:
            execute_query("""
                INSERT INTO remediation_actions
                (alert_id, device_id, rule_name, action_type, action_params, status)
                VALUES (%s, %s, %s, %s, %s, 'pending')
            """, (
                alert.get('id'),
                alert.get('device_id'),
                rule.name,
                rule.action.value,
                json.dumps(rule.action_params)
            ), fetch=False)

            result = execute_query("SELECT LAST_INSERT_ID() as id")
            return result[0]['id'] if result else 0
        except Exception as e:
            print(f"Error creating pending action: {e}")
            return 0

    def _log_action(self, alert: Dict, rule: RemediationRule, success: bool, result: str):
        """Log executed action"""
        try:
            status = 'executed' if success else 'failed'
            execute_query("""
                INSERT INTO remediation_actions
                (alert_id, device_id, rule_name, action_type, action_params, status, result, executed_at)
                VALUES (%s, %s, %s, %s, %s, %s, %s, NOW())
            """, (
                alert.get('id'),
                alert.get('device_id'),
                rule.name,
                rule.action.value,
                json.dumps(rule.action_params),
                status,
                result
            ), fetch=False)
        except Exception as e:
            print(f"Error logging action: {e}")

    def approve_action(self, action_id: int, approved_by: str) -> Tuple[bool, str]:
        """Approve and execute a pending action"""
        try:
            action = execute_query(
                "SELECT * FROM remediation_actions WHERE id = %s AND status = 'pending'",
                (action_id,)
            )

            if not action:
                return False, "Action not found or already processed"

            action = dict(action[0])

            # Get device and alert
            device = execute_query("SELECT * FROM devices WHERE id = %s", (action['device_id'],))
            device = dict(device[0]) if device else {}

            alert = execute_query("SELECT * FROM anomaly_alerts WHERE id = %s", (action['alert_id'],))
            alert = dict(alert[0]) if alert else {}

            # Execute
            action_type = ActionType(action['action_type'])
            params = json.loads(action['action_params'] or '{}')

            success, result = self.execute_action(action_type, params, device, alert)

            # Update status
            execute_query("""
                UPDATE remediation_actions
                SET status = %s, result = %s, executed_at = NOW(), executed_by = %s
                WHERE id = %s
            """, (
                'executed' if success else 'failed',
                result,
                approved_by,
                action_id
            ), fetch=False)

            return success, result

        except Exception as e:
            return False, f"Error: {e}"

    def reject_action(self, action_id: int, rejected_by: str) -> bool:
        """Reject a pending action"""
        try:
            execute_query("""
                UPDATE remediation_actions
                SET status = 'skipped', result = 'Rejected by admin', executed_by = %s
                WHERE id = %s AND status = 'pending'
            """, (rejected_by, action_id), fetch=False)
            return True
        except:
            return False

    def get_pending_actions(self) -> List[Dict]:
        """Get all pending actions awaiting approval"""
        try:
            actions = execute_query("""
                SELECT ra.*, d.ip_address, d.name as device_name
                FROM remediation_actions ra
                LEFT JOIN devices d ON ra.device_id = d.id
                WHERE ra.status = 'pending'
                ORDER BY ra.created_at DESC
            """)
            return [dict(a) for a in actions] if actions else []
        except:
            return []

    def process_open_alerts(self) -> int:
        """Process all open alerts for remediation"""
        alerts = execute_query("""
            SELECT * FROM anomaly_alerts
            WHERE status = 'open'
            AND id NOT IN (
                SELECT DISTINCT alert_id FROM remediation_actions
                WHERE alert_id IS NOT NULL
            )
            ORDER BY created_at ASC
            LIMIT 50
        """)

        if not alerts:
            return 0

        processed = 0
        for alert in alerts:
            result = self.process_alert(dict(alert))
            if result:
                processed += 1
                print(f"  Alert #{alert['id']}: {result}")

        return processed


def main():
    """Run remediation engine"""
    print("=" * 50)
    print("Smart Network Monitor - Auto-Remediation Engine")
    print("=" * 50)

    engine = RemediationEngine()

    print(f"\nEngine enabled: {engine.enabled}")
    print(f"Dry run mode: {engine.dry_run}")
    print(f"Loaded {len(engine.rules)} rules")

    if '--list-rules' in sys.argv:
        print("\nConfigured rules:")
        for rule in engine.rules:
            print(f"  - {rule.name}: {rule.alert_type} ({','.join(rule.severity)}) -> {rule.action.value}")
        return

    if '--once' in sys.argv:
        count = engine.process_open_alerts()
        print(f"\nProcessed {count} alerts")
    else:
        print("\nRunning in continuous mode (Ctrl+C to stop)...")
        interval = int(os.getenv('REMEDIATION_INTERVAL', '60'))

        while True:
            try:
                count = engine.process_open_alerts()
                if count > 0:
                    print(f"Processed {count} alerts")
                time.sleep(interval)
            except KeyboardInterrupt:
                print("\nStopping...")
                break
            except Exception as e:
                print(f"Error: {e}")
                time.sleep(interval)


if __name__ == "__main__":
    main()
