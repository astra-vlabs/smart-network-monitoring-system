"""
Alert Notification System - Sends alerts via Email, Webhook, SMS
Supports multiple notification channels with configurable rules
"""

import os
import sys
import json
import smtplib
import requests
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from datetime import datetime
from typing import Dict, List, Optional
from dotenv import load_dotenv

# Add parent directory to path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
from db.database import execute_query

load_dotenv(os.path.join(os.path.dirname(__file__), '..', '.env'))


class NotificationChannel:
    """Base class for notification channels"""

    def send(self, alert: Dict, device: Dict) -> bool:
        raise NotImplementedError


class EmailNotifier(NotificationChannel):
    """Send alerts via SMTP email"""

    def __init__(self):
        self.smtp_host = os.getenv('SMTP_HOST', 'smtp.gmail.com')
        self.smtp_port = int(os.getenv('SMTP_PORT', '587'))
        self.smtp_user = os.getenv('SMTP_USER', '')
        self.smtp_pass = os.getenv('SMTP_PASS', '')
        self.from_addr = os.getenv('SMTP_FROM', self.smtp_user)
        self.to_addrs = os.getenv('ALERT_EMAIL_TO', '').split(',')
        self.enabled = bool(self.smtp_user and self.smtp_pass)

    def send(self, alert: Dict, device: Dict) -> bool:
        if not self.enabled:
            print("  [Email] Not configured (SMTP_USER/SMTP_PASS missing)")
            return False

        if not self.to_addrs or not self.to_addrs[0]:
            print("  [Email] No recipients configured (ALERT_EMAIL_TO)")
            return False

        try:
            subject = f"[{alert['severity'].upper()}] Network Alert: {alert['alert_type']} on {device.get('name', device.get('ip_address', 'Unknown'))}"

            body = f"""
Network Monitoring Alert
========================

Severity: {alert['severity'].upper()}
Alert Type: {alert['alert_type']}
Device: {device.get('name', 'N/A')} ({device.get('ip_address', 'N/A')})
Time: {alert['created_at']}

Description:
{alert['description']}

Anomaly Score: {alert.get('anomaly_score', 'N/A')}

---
Smart Network Monitoring System
"""

            msg = MIMEMultipart()
            msg['From'] = self.from_addr
            msg['To'] = ', '.join(self.to_addrs)
            msg['Subject'] = subject
            msg.attach(MIMEText(body, 'plain'))

            with smtplib.SMTP(self.smtp_host, self.smtp_port) as server:
                server.starttls()
                server.login(self.smtp_user, self.smtp_pass)
                server.sendmail(self.from_addr, self.to_addrs, msg.as_string())

            print(f"  [Email] Sent to {', '.join(self.to_addrs)}")
            return True

        except Exception as e:
            print(f"  [Email] Failed: {e}")
            return False


class WebhookNotifier(NotificationChannel):
    """Send alerts via HTTP webhook (Slack, Discord, Teams, custom)"""

    def __init__(self):
        self.webhook_url = os.getenv('ALERT_WEBHOOK_URL', '')
        self.webhook_type = os.getenv('ALERT_WEBHOOK_TYPE', 'generic')  # slack, discord, teams, generic
        self.enabled = bool(self.webhook_url)

    def _format_slack(self, alert: Dict, device: Dict) -> Dict:
        """Format for Slack incoming webhook"""
        color = {'critical': '#dc3545', 'high': '#fd7e14', 'medium': '#ffc107', 'low': '#17a2b8'}.get(alert['severity'], '#6c757d')

        return {
            "attachments": [{
                "color": color,
                "title": f"{alert['severity'].upper()}: {alert['alert_type']}",
                "text": alert['description'],
                "fields": [
                    {"title": "Device", "value": f"{device.get('name', 'N/A')} ({device.get('ip_address', 'N/A')})", "short": True},
                    {"title": "Severity", "value": alert['severity'].upper(), "short": True},
                    {"title": "Time", "value": str(alert['created_at']), "short": True},
                    {"title": "Score", "value": str(alert.get('anomaly_score', 'N/A')), "short": True}
                ],
                "footer": "Smart Network Monitoring System"
            }]
        }

    def _format_discord(self, alert: Dict, device: Dict) -> Dict:
        """Format for Discord webhook"""
        color = {'critical': 0xdc3545, 'high': 0xfd7e14, 'medium': 0xffc107, 'low': 0x17a2b8}.get(alert['severity'], 0x6c757d)

        return {
            "embeds": [{
                "title": f"{alert['severity'].upper()}: {alert['alert_type']}",
                "description": alert['description'],
                "color": color,
                "fields": [
                    {"name": "Device", "value": f"{device.get('name', 'N/A')} ({device.get('ip_address', 'N/A')})", "inline": True},
                    {"name": "Severity", "value": alert['severity'].upper(), "inline": True},
                    {"name": "Score", "value": str(alert.get('anomaly_score', 'N/A')), "inline": True}
                ],
                "timestamp": datetime.utcnow().isoformat(),
                "footer": {"text": "Smart Network Monitoring System"}
            }]
        }

    def _format_teams(self, alert: Dict, device: Dict) -> Dict:
        """Format for Microsoft Teams webhook"""
        color = {'critical': 'dc3545', 'high': 'fd7e14', 'medium': 'ffc107', 'low': '17a2b8'}.get(alert['severity'], '6c757d')

        return {
            "@type": "MessageCard",
            "@context": "http://schema.org/extensions",
            "themeColor": color,
            "summary": f"{alert['severity'].upper()}: {alert['alert_type']}",
            "sections": [{
                "activityTitle": f"{alert['severity'].upper()}: {alert['alert_type']}",
                "facts": [
                    {"name": "Device", "value": f"{device.get('name', 'N/A')} ({device.get('ip_address', 'N/A')})"},
                    {"name": "Description", "value": alert['description']},
                    {"name": "Severity", "value": alert['severity'].upper()},
                    {"name": "Time", "value": str(alert['created_at'])},
                    {"name": "Score", "value": str(alert.get('anomaly_score', 'N/A'))}
                ],
                "markdown": True
            }]
        }

    def _format_generic(self, alert: Dict, device: Dict) -> Dict:
        """Generic JSON format"""
        return {
            "event": "network_alert",
            "timestamp": datetime.utcnow().isoformat(),
            "alert": {
                "id": alert.get('id'),
                "type": alert['alert_type'],
                "severity": alert['severity'],
                "description": alert['description'],
                "score": alert.get('anomaly_score'),
                "created_at": str(alert['created_at'])
            },
            "device": {
                "id": device.get('id'),
                "name": device.get('name'),
                "ip_address": device.get('ip_address'),
                "status": device.get('status')
            }
        }

    def send(self, alert: Dict, device: Dict) -> bool:
        if not self.enabled:
            print("  [Webhook] Not configured (ALERT_WEBHOOK_URL missing)")
            return False

        try:
            formatters = {
                'slack': self._format_slack,
                'discord': self._format_discord,
                'teams': self._format_teams,
                'generic': self._format_generic
            }

            formatter = formatters.get(self.webhook_type, self._format_generic)
            payload = formatter(alert, device)

            response = requests.post(
                self.webhook_url,
                json=payload,
                headers={'Content-Type': 'application/json'},
                timeout=10
            )

            if response.status_code in (200, 201, 204):
                print(f"  [Webhook] Sent to {self.webhook_type}")
                return True
            else:
                print(f"  [Webhook] Failed: HTTP {response.status_code}")
                return False

        except Exception as e:
            print(f"  [Webhook] Failed: {e}")
            return False


class SMSNotifier(NotificationChannel):
    """Send alerts via SMS (Twilio)"""

    def __init__(self):
        self.account_sid = os.getenv('TWILIO_ACCOUNT_SID', '')
        self.auth_token = os.getenv('TWILIO_AUTH_TOKEN', '')
        self.from_number = os.getenv('TWILIO_FROM_NUMBER', '')
        self.to_numbers = os.getenv('ALERT_SMS_TO', '').split(',')
        self.enabled = bool(self.account_sid and self.auth_token and self.from_number)

    def send(self, alert: Dict, device: Dict) -> bool:
        if not self.enabled:
            print("  [SMS] Not configured (TWILIO credentials missing)")
            return False

        if not self.to_numbers or not self.to_numbers[0]:
            print("  [SMS] No recipients configured (ALERT_SMS_TO)")
            return False

        try:
            message = f"[{alert['severity'].upper()}] {alert['alert_type']} on {device.get('name', device.get('ip_address', 'Unknown'))}: {alert['description'][:100]}"

            url = f"https://api.twilio.com/2010-04-01/Accounts/{self.account_sid}/Messages.json"

            for to_number in self.to_numbers:
                if not to_number.strip():
                    continue

                response = requests.post(
                    url,
                    data={
                        'From': self.from_number,
                        'To': to_number.strip(),
                        'Body': message
                    },
                    auth=(self.account_sid, self.auth_token),
                    timeout=10
                )

                if response.status_code == 201:
                    print(f"  [SMS] Sent to {to_number}")
                else:
                    print(f"  [SMS] Failed for {to_number}: {response.status_code}")

            return True

        except Exception as e:
            print(f"  [SMS] Failed: {e}")
            return False


class AlertNotifier:
    """Main notification manager"""

    def __init__(self):
        self.channels = {
            'email': EmailNotifier(),
            'webhook': WebhookNotifier(),
            'sms': SMSNotifier()
        }

        # Severity thresholds for each channel
        self.severity_thresholds = {
            'email': os.getenv('NOTIFY_EMAIL_SEVERITY', 'critical,high,medium').split(','),
            'webhook': os.getenv('NOTIFY_WEBHOOK_SEVERITY', 'critical,high,medium,low').split(','),
            'sms': os.getenv('NOTIFY_SMS_SEVERITY', 'critical').split(',')
        }

    def should_notify(self, channel: str, severity: str) -> bool:
        """Check if this severity should trigger notification on this channel"""
        thresholds = self.severity_thresholds.get(channel, [])
        return severity.lower() in [t.strip().lower() for t in thresholds]

    def get_device(self, device_id: int) -> Optional[Dict]:
        """Get device info from database"""
        result = execute_query(
            "SELECT * FROM devices WHERE id = %s",
            (device_id,)
        )
        return result[0] if result else None

    def notify(self, alert: Dict) -> Dict[str, bool]:
        """Send notification through all configured channels"""
        results = {}

        device = self.get_device(alert.get('device_id'))
        if not device:
            device = {'name': 'Unknown', 'ip_address': 'Unknown'}

        severity = alert.get('severity', 'medium')

        print(f"\nSending notifications for alert #{alert.get('id')} ({severity})...")

        for channel_name, channel in self.channels.items():
            if self.should_notify(channel_name, severity):
                results[channel_name] = channel.send(alert, device)
            else:
                results[channel_name] = None  # Skipped due to severity threshold

        # Log notification attempt
        self._log_notification(alert, results)

        return results

    def _log_notification(self, alert: Dict, results: Dict[str, bool]):
        """Log notification results to database"""
        try:
            channels_notified = [k for k, v in results.items() if v is True]
            if channels_notified:
                execute_query(
                    """UPDATE anomaly_alerts
                       SET notified_at = NOW(), notification_channels = %s
                       WHERE id = %s""",
                    (','.join(channels_notified), alert.get('id')),
                    fetch=False
                )
        except Exception as e:
            print(f"  Warning: Could not log notification: {e}")

    def process_pending_alerts(self) -> int:
        """Process all unnotified alerts"""
        alerts = execute_query(
            """SELECT * FROM anomaly_alerts
               WHERE notified_at IS NULL
               AND status = 'open'
               ORDER BY created_at ASC
               LIMIT 50"""
        )

        if not alerts:
            return 0

        print(f"Processing {len(alerts)} pending alerts...")

        for alert in alerts:
            self.notify(dict(alert))

        return len(alerts)


def add_notification_columns():
    """Add notification tracking columns to anomaly_alerts table"""
    try:
        # Check if columns exist
        execute_query(
            """ALTER TABLE anomaly_alerts
               ADD COLUMN IF NOT EXISTS notified_at DATETIME NULL,
               ADD COLUMN IF NOT EXISTS notification_channels VARCHAR(255) NULL""",
            fetch=False
        )
        print("Notification columns added/verified")
    except Exception as e:
        # MySQL doesn't support IF NOT EXISTS for columns, try alternative
        try:
            execute_query("ALTER TABLE anomaly_alerts ADD COLUMN notified_at DATETIME NULL", fetch=False)
        except:
            pass
        try:
            execute_query("ALTER TABLE anomaly_alerts ADD COLUMN notification_channels VARCHAR(255) NULL", fetch=False)
        except:
            pass


def main():
    """Run notification processor"""
    import time

    print("=" * 50)
    print("Smart Network Monitor - Alert Notifier")
    print("=" * 50)

    # Add columns if needed
    add_notification_columns()

    notifier = AlertNotifier()

    # Show configured channels
    print("\nConfigured channels:")
    for name, channel in notifier.channels.items():
        status = "Enabled" if channel.enabled else "Disabled"
        print(f"  {name}: {status}")

    print("\nSeverity thresholds:")
    for channel, severities in notifier.severity_thresholds.items():
        print(f"  {channel}: {', '.join(severities)}")

    # Process mode
    if '--once' in sys.argv:
        count = notifier.process_pending_alerts()
        print(f"\nProcessed {count} alerts")
    else:
        print("\nRunning in continuous mode (Ctrl+C to stop)...")
        interval = int(os.getenv('NOTIFY_INTERVAL', '30'))

        while True:
            try:
                count = notifier.process_pending_alerts()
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
