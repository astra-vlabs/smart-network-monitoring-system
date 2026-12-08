"""Syslog Server - Receives and stores syslog messages from network devices"""

import os
import sys
import re
import socket
import threading
from datetime import datetime
from dotenv import load_dotenv

# Add parent directory to path for imports
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from db.database import insert_syslog_event, get_device_by_ip

load_dotenv(os.path.join(os.path.dirname(__file__), '..', '.env'))

SYSLOG_HOST = os.getenv('SYSLOG_HOST', '0.0.0.0')
SYSLOG_PORT = int(os.getenv('SYSLOG_PORT', 5140))

# Syslog severity levels
SEVERITY_NAMES = {
    0: 'Emergency',
    1: 'Alert',
    2: 'Critical',
    3: 'Error',
    4: 'Warning',
    5: 'Notice',
    6: 'Informational',
    7: 'Debug'
}

# Syslog facility codes
FACILITY_NAMES = {
    0: 'kern', 1: 'user', 2: 'mail', 3: 'daemon',
    4: 'auth', 5: 'syslog', 6: 'lpr', 7: 'news',
    8: 'uucp', 9: 'cron', 10: 'authpriv', 11: 'ftp',
    16: 'local0', 17: 'local1', 18: 'local2', 19: 'local3',
    20: 'local4', 21: 'local5', 22: 'local6', 23: 'local7'
}

# Event classification patterns
EVENT_PATTERNS = [
    (re.compile(r'link.*(down|fail)', re.I), 'LINK_DOWN'),
    (re.compile(r'link.*(up|restored)', re.I), 'LINK_UP'),
    (re.compile(r'interface.*(down|fail)', re.I), 'LINK_DOWN'),
    (re.compile(r'interface.*(up|active)', re.I), 'LINK_UP'),
    (re.compile(r'(auth|login|password).*(fail|invalid|denied|reject)', re.I), 'AUTH_FAIL'),
    (re.compile(r'(config|configuration).*(change|modify|update)', re.I), 'CONFIG_CHANGE'),
    (re.compile(r'(firewall|acl|access).*(deny|block|drop|reject)', re.I), 'FIREWALL_DENY'),
    (re.compile(r'(denied|blocked|dropped|rejected)', re.I), 'FIREWALL_DENY'),
]


def parse_syslog_message(data, source_ip):
    """Parse a syslog message according to RFC 3164"""
    try:
        message = data.decode('utf-8', errors='replace').strip()
    except:
        message = str(data).strip()

    # Default values
    severity = 6  # Informational
    facility = 1  # User
    hostname = source_ip
    timestamp = datetime.utcnow()

    # Try to parse PRI field <PRI>
    pri_match = re.match(r'^<(\d+)>', message)
    if pri_match:
        pri = int(pri_match.group(1))
        facility = pri >> 3
        severity = pri & 0x07
        message = message[pri_match.end():]

    # Try to parse timestamp and hostname
    # Format: "Mon DD HH:MM:SS hostname"
    ts_match = re.match(r'^([A-Za-z]{3}\s+\d{1,2}\s+\d{2}:\d{2}:\d{2})\s+(\S+)\s+', message)
    if ts_match:
        # Parse timestamp (add current year)
        ts_str = ts_match.group(1)
        hostname = ts_match.group(2)
        message = message[ts_match.end():]
        try:
            year = datetime.utcnow().year
            timestamp = datetime.strptime(f"{year} {ts_str}", "%Y %b %d %H:%M:%S")
        except:
            pass

    return {
        'timestamp': timestamp,
        'severity': severity,
        'facility': facility,
        'hostname': hostname,
        'source_ip': source_ip,
        'message': message.strip()
    }


def classify_event(message):
    """Classify syslog message into event type"""
    for pattern, event_type in EVENT_PATTERNS:
        if pattern.search(message):
            return event_type
    return 'GENERAL'


def handle_syslog_message(data, source_ip):
    """Process and store a syslog message"""
    parsed = parse_syslog_message(data, source_ip)
    event_type = classify_event(parsed['message'])

    # Try to find device by IP
    device = get_device_by_ip(source_ip)
    device_id = device['id'] if device else None

    # Store in database
    try:
        insert_syslog_event(
            device_id=device_id,
            ts=parsed['timestamp'],
            severity=parsed['severity'],
            facility=parsed['facility'],
            hostname=parsed['hostname'],
            source_ip=source_ip,
            message=parsed['message'],
            event_type=event_type
        )

        severity_name = SEVERITY_NAMES.get(parsed['severity'], 'Unknown')
        print(f"[{parsed['timestamp']}] {severity_name}: {source_ip} - {event_type} - {parsed['message'][:80]}")

    except Exception as e:
        print(f"Error storing syslog: {e}")


class SyslogUDPHandler:
    """UDP Syslog server handler"""

    def __init__(self, host, port):
        self.host = host
        self.port = port
        self.sock = None
        self.running = False

    def start(self):
        """Start the UDP server"""
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)

        try:
            self.sock.bind((self.host, self.port))
        except PermissionError:
            print(f"Error: Cannot bind to port {self.port}. Try a port > 1024 or run as admin.")
            sys.exit(1)
        except OSError as e:
            print(f"Error binding socket: {e}")
            sys.exit(1)

        self.running = True
        print(f"Syslog server listening on {self.host}:{self.port} (UDP)")

        while self.running:
            try:
                self.sock.settimeout(1.0)
                data, addr = self.sock.recvfrom(4096)
                source_ip = addr[0]

                # Handle in thread to not block
                thread = threading.Thread(
                    target=handle_syslog_message,
                    args=(data, source_ip)
                )
                thread.daemon = True
                thread.start()

            except socket.timeout:
                continue
            except Exception as e:
                if self.running:
                    print(f"Error receiving: {e}")

    def stop(self):
        """Stop the server"""
        self.running = False
        if self.sock:
            self.sock.close()


def send_test_message(host='127.0.0.1', port=5140):
    """Send a test syslog message"""
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    messages = [
        '<134>Jan 31 12:00:00 router1 Interface GigabitEthernet0/1 link down',
        '<133>Jan 31 12:01:00 router1 Interface GigabitEthernet0/1 link up',
        '<132>Jan 31 12:02:00 firewall1 Denied TCP 192.168.1.100:54321 -> 10.0.0.1:22',
        '<131>Jan 31 12:03:00 switch1 Authentication failure for user admin from 192.168.1.50',
        '<134>Jan 31 12:04:00 router1 Configuration changed by admin',
    ]
    for msg in messages:
        sock.sendto(msg.encode(), (host, port))
        print(f"Sent: {msg}")
    sock.close()


def main():
    """Main entry point"""
    print("=" * 50)
    print("Smart Network Monitor - Syslog Server")
    print("=" * 50)
    print(f"Listening on: {SYSLOG_HOST}:{SYSLOG_PORT}")
    print()

    # Check for test mode
    if len(sys.argv) > 1 and sys.argv[1] == '--test':
        print("Sending test messages...")
        send_test_message(port=SYSLOG_PORT)
        return

    server = SyslogUDPHandler(SYSLOG_HOST, SYSLOG_PORT)

    try:
        server.start()
    except KeyboardInterrupt:
        print("\nStopping syslog server...")
        server.stop()


if __name__ == "__main__":
    main()
