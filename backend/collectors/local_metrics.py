"""
Local System Metrics Collector
Collects CPU, RAM, Disk, Network metrics from the host machine running SwatchMonitor
"""

import os
import sys
import time
import socket
import psutil
import argparse
from datetime import datetime
from dotenv import load_dotenv

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
from db.database import execute_query

load_dotenv(os.path.join(os.path.dirname(__file__), '..', '.env'))


def get_host_device_id():
    """Get the device_id for the host PC from the database"""
    try:
        # Get host IP
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        host_ip = s.getsockname()[0]
        s.close()

        result = execute_query("SELECT id FROM devices WHERE ip_address = %s", (host_ip,))
        if result:
            return result[0]['id']
        else:
            print(f"[WARNING] Host device not found in database (IP: {host_ip})")
            return None
    except Exception as e:
        print(f"[ERROR] Cannot determine host device: {e}")
        return None


def collect_system_metrics():
    """Collect comprehensive system metrics"""
    try:
        # CPU metrics
        cpu_percent = psutil.cpu_percent(interval=1)
        cpu_count = psutil.cpu_count()
        cpu_freq = psutil.cpu_freq()

        # Memory metrics
        mem = psutil.virtual_memory()
        mem_percent = mem.percent
        mem_total = mem.total
        mem_used = mem.used
        mem_available = mem.available

        # Disk metrics
        disk = psutil.disk_usage('/')
        disk_percent = disk.percent
        disk_total = disk.total
        disk_used = disk.used

        # Network metrics
        net_io = psutil.net_io_counters()
        bytes_sent = net_io.bytes_sent
        bytes_recv = net_io.bytes_recv
        packets_sent = net_io.packets_sent
        packets_recv = net_io.packets_recv

        # System info
        boot_time = psutil.boot_time()
        uptime_seconds = time.time() - boot_time

        return {
            'cpu_usage': cpu_percent,
            'cpu_count': cpu_count,
            'cpu_freq': cpu_freq.current if cpu_freq else 0,
            'ram_usage': mem_percent,
            'ram_total': mem_total,
            'ram_used': mem_used,
            'ram_available': mem_available,
            'disk_usage': disk_percent,
            'disk_total': disk_total,
            'disk_used': disk_used,
            'bytes_sent': bytes_sent,
            'bytes_recv': bytes_recv,
            'packets_sent': packets_sent,
            'packets_recv': packets_recv,
            'uptime': int(uptime_seconds)
        }
    except Exception as e:
        print(f"[ERROR] Failed to collect metrics: {e}")
        return None


def calculate_deltas(current, previous):
    """Calculate per-second rates from counter deltas"""
    if not previous:
        return {}

    time_delta = 60  # Assume 1-minute interval for now

    return {
        'in_octets': max(0, (current['bytes_recv'] - previous['bytes_recv']) / time_delta),
        'out_octets': max(0, (current['bytes_sent'] - previous['bytes_sent']) / time_delta),
        'in_packets': max(0, (current['packets_recv'] - previous['packets_recv']) / time_delta),
        'out_packets': max(0, (current['packets_sent'] - previous['packets_sent']) / time_delta),
    }


def store_metrics(device_id, metrics, deltas=None):
    """Store metrics in database (snmp_metrics table format)"""
    try:
        # Use deltas if available, otherwise use raw counters
        in_octets = deltas['in_octets'] if deltas else 0
        out_octets = deltas['out_octets'] if deltas else 0

        execute_query("""
            INSERT INTO snmp_metrics
            (device_id, ts, cpu_usage, ram_usage, uptime,
             in_octets, out_octets, in_errors, out_errors,
             in_discards, out_discards)
            VALUES (%s, NOW(), %s, %s, %s, %s, %s, 0, 0, 0, 0)
        """, (
            device_id,
            metrics['cpu_usage'],
            metrics['ram_usage'],
            metrics['uptime'],
            int(in_octets),
            int(out_octets)
        ), fetch=False)

        return True
    except Exception as e:
        print(f"[ERROR] Failed to store metrics: {e}")
        return False


def main_loop(interval=60):
    """Main collection loop"""
    print("="*70)
    print("  Local System Metrics Collector - Host PC Monitoring")
    print("="*70)
    print()

    device_id = get_host_device_id()
    if not device_id:
        print("[FATAL] Cannot identify host device in database. Run discovery first.")
        return

    print(f"[+] Monitoring host device ID: {device_id}")
    print(f"[+] Collection interval: {interval} seconds")
    print(f"[+] Press Ctrl+C to stop")
    print()

    previous_metrics = None
    cycle = 1

    try:
        while True:
            print(f"[Cycle {cycle}] {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")

            # Collect metrics
            metrics = collect_system_metrics()
            if not metrics:
                print("  [X] Metric collection failed, retrying next cycle...")
                time.sleep(interval)
                cycle += 1
                continue

            # Calculate deltas for network counters
            deltas = calculate_deltas(metrics, previous_metrics) if previous_metrics else None

            # Store in database
            if store_metrics(device_id, metrics, deltas):
                print(f"  [+] CPU: {metrics['cpu_usage']:.1f}%  |  "
                      f"RAM: {metrics['ram_usage']:.1f}%  |  "
                      f"Disk: {metrics['disk_usage']:.1f}%")
                if deltas:
                    print(f"  [+] Network In: {deltas['in_octets']:.0f} B/s  |  "
                          f"Out: {deltas['out_octets']:.0f} B/s")
            else:
                print("  [X] Failed to store metrics")

            previous_metrics = metrics

            print(f"  Next collection in {interval} seconds...\n")
            time.sleep(interval)
            cycle += 1

    except KeyboardInterrupt:
        print("\n\n[*] Metrics collection stopped by user.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description='Local System Metrics Collector')
    parser.add_argument('--interval', type=int, default=60,
                        help='Collection interval in seconds (default: 60)')
    parser.add_argument('--once', action='store_true',
                        help='Collect once and exit (no loop)')
    args = parser.parse_args()

    if args.once:
        device_id = get_host_device_id()
        if device_id:
            metrics = collect_system_metrics()
            if metrics:
                if store_metrics(device_id, metrics):
                    print(f"[+] Metrics collected: CPU {metrics['cpu_usage']:.1f}%, "
                          f"RAM {metrics['ram_usage']:.1f}%")
                else:
                    print("[X] Failed to store metrics")
    else:
        main_loop(args.interval)
