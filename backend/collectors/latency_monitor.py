"""
Network Latency Monitor
Pings all online devices and tracks latency, packet loss, and availability
"""

import os
import sys
import time
import platform
import subprocess
import re
import argparse
from datetime import datetime
from concurrent.futures import ThreadPoolExecutor, as_completed
from dotenv import load_dotenv

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
from db.database import execute_query

load_dotenv(os.path.join(os.path.dirname(__file__), '..', '.env'))


def ping_device(ip_address, count=4):
    """
    Ping a device and return latency metrics
    Returns: (avg_rtt_ms, packet_loss_pct, reachable)
    """
    try:
        system = platform.system().lower()

        if system == 'windows':
            cmd = ['ping', '-n', str(count), '-w', '1000', ip_address]
        else:
            cmd = ['ping', '-c', str(count), '-W', '1', ip_address]

        result = subprocess.run(cmd, capture_output=True, text=True, timeout=10)
        output = result.stdout

        if system == 'windows':
            # Parse Windows ping output
            # Example: "Average = 15ms"
            avg_match = re.search(r'Average = (\d+)ms', output)
            loss_match = re.search(r'\((\d+)% loss\)', output)

            if avg_match:
                avg_rtt = float(avg_match.group(1))
                packet_loss = float(loss_match.group(1)) if loss_match else 0
                reachable = True
            else:
                avg_rtt = None
                packet_loss = 100
                reachable = False
        else:
            # Parse Linux/Unix ping output
            avg_match = re.search(r'min/avg/max/[a-z]+ = [\d.]+/([\d.]+)/', output)
            loss_match = re.search(r'(\d+)% packet loss', output)

            if avg_match:
                avg_rtt = float(avg_match.group(1))
                packet_loss = float(loss_match.group(1)) if loss_match else 0
                reachable = True
            else:
                avg_rtt = None
                packet_loss = 100
                reachable = False

        return (avg_rtt, packet_loss, reachable)

    except (subprocess.TimeoutExpired, Exception) as e:
        return (None, 100, False)


def get_active_devices():
    """Get all devices that should be monitored"""
    try:
        devices = execute_query("""
            SELECT id, ip_address, COALESCE(name, sys_name, ip_address) as device_name, status
            FROM devices
            WHERE status IN ('online', 'verified', 'offline')
            AND ip_address NOT LIKE '224.%'
            AND ip_address NOT LIKE '239.%'
            AND ip_address NOT LIKE '%.255'
            ORDER BY status, ip_address
        """)
        return devices or []
    except Exception as e:
        print(f"[ERROR] Failed to fetch devices: {e}")
        return []


def store_latency_metrics(device_id, avg_rtt, packet_loss, reachable):
    """
    Store latency metrics in snmp_metrics table
    (We use snmp_metrics for consistency, even though this is ICMP-based)
    """
    try:
        # Update device status based on reachability
        new_status = 'online' if reachable else 'offline'

        execute_query("""
            UPDATE devices
            SET status = %s, last_seen = NOW()
            WHERE id = %s
        """, (new_status, device_id), fetch=False)

        # Store latency as a metric (we can extend schema later for dedicated latency table)
        # For now, we'll use the existing snmp_metrics table with latency info
        if reachable and avg_rtt is not None:
            execute_query("""
                INSERT INTO snmp_metrics
                (device_id, ts, cpu_usage, ram_usage, uptime,
                 in_octets, out_octets, in_errors, out_errors,
                 in_discards, out_discards)
                VALUES (%s, NOW(), 0, 0, 0, %s, %s, 0, 0, 0, 0)
            """, (device_id, int(avg_rtt * 100), int(packet_loss)), fetch=False)

        return True
    except Exception as e:
        print(f"[ERROR] Failed to store latency for device {device_id}: {e}")
        return False


def monitor_device(device):
    """Monitor a single device (for parallel execution)"""
    device_id = device['id']
    ip_address = device['ip_address']
    device_name = device['device_name']

    avg_rtt, packet_loss, reachable = ping_device(ip_address)

    store_latency_metrics(device_id, avg_rtt, packet_loss, reachable)

    status_icon = "[+]" if reachable else "[X]"
    if reachable and avg_rtt is not None:
        return f"  {status_icon} {ip_address:15} | {device_name[:30]:30} | {avg_rtt:6.1f}ms | {packet_loss:3.0f}% loss"
    else:
        return f"  {status_icon} {ip_address:15} | {device_name[:30]:30} | UNREACHABLE"


def main_loop(interval=60, max_workers=10):
    """Main monitoring loop with parallel ping execution"""
    print("="*70)
    print("  Network Latency Monitor - Device Availability & RTT Tracking")
    print("="*70)
    print()
    print(f"[+] Monitoring interval: {interval} seconds")
    print(f"[+] Parallel workers: {max_workers}")
    print(f"[+] Press Ctrl+C to stop")
    print()

    cycle = 1

    try:
        while True:
            print(f"[Cycle {cycle}] {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
            print("-" * 70)

            devices = get_active_devices()

            if not devices:
                print("  [!] No devices to monitor. Run discovery first.")
            else:
                print(f"  Monitoring {len(devices)} devices...\n")

                # Ping devices in parallel for speed
                with ThreadPoolExecutor(max_workers=max_workers) as executor:
                    futures = {executor.submit(monitor_device, device): device for device in devices}

                    for future in as_completed(futures):
                        result = future.result()
                        print(result)

                print()

            print(f"  Next scan in {interval} seconds...\n")
            time.sleep(interval)
            cycle += 1

    except KeyboardInterrupt:
        print("\n\n[*] Latency monitoring stopped by user.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description='Network Latency Monitor')
    parser.add_argument('--interval', type=int, default=60,
                        help='Monitoring interval in seconds (default: 60)')
    parser.add_argument('--workers', type=int, default=10,
                        help='Number of parallel ping workers (default: 10)')
    parser.add_argument('--once', action='store_true',
                        help='Run once and exit (no loop)')
    args = parser.parse_args()

    if args.once:
        devices = get_active_devices()
        print(f"[+] Pinging {len(devices)} devices...")
        for device in devices:
            result = monitor_device(device)
            print(result)
    else:
        main_loop(args.interval, args.workers)
