"""
Smart Network Discovery - Intelligent baseline device detection
This script ensures the system always knows about the fundamental network devices:
1. Router/Gateway (network core)
2. Host PC (where SwatchMonitor runs)
3. Any other discovered devices
"""

import os
import sys
import subprocess
import platform
import ipaddress
import socket
import time
from datetime import datetime
from dotenv import load_dotenv

# Add parent directory to path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
from db.database import execute_query

load_dotenv(os.path.join(os.path.dirname(__file__), '..', '.env'))


def get_host_info():
    """Get this machine's network information"""
    try:
        # Get hostname
        hostname = socket.gethostname()

        # Get local IP
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.settimeout(2)
        s.connect(("8.8.8.8", 80))
        local_ip = s.getsockname()[0]
        s.close()

        return {
            'hostname': hostname,
            'ip': local_ip,
            'type': 'workstation'
        }
    except Exception as e:
        print(f"  ERROR: Cannot detect host machine info: {e}")
        return None


def get_gateway_info():
    """Get default gateway (router) information"""
    try:
        gateway_ip = None

        if platform.system().lower() == 'windows':
            result = subprocess.run(['ipconfig'], capture_output=True, text=True, timeout=10)
            for line in result.stdout.split('\n'):
                if 'Default Gateway' in line or 'Standardgateway' in line:
                    parts = line.split(':')
                    if len(parts) >= 2:
                        gw = parts[-1].strip()
                        if gw:
                            try:
                                ipaddress.ip_address(gw)
                                gateway_ip = gw
                                break
                            except ValueError:
                                continue
        else:
            result = subprocess.run(['ip', 'route', 'show', 'default'],
                                   capture_output=True, text=True, timeout=10)
            parts = result.stdout.split()
            if 'via' in parts:
                idx = parts.index('via') + 1
                if idx < len(parts):
                    gateway_ip = parts[idx]

        if gateway_ip:
            return {
                'ip': gateway_ip,
                'type': 'router',
                'name': 'Default Gateway'
            }
        return None
    except Exception as e:
        print(f"  ERROR: Cannot detect gateway: {e}")
        return None


def get_network_range():
    """Get network range from host IP and subnet mask"""
    try:
        if platform.system().lower() == 'windows':
            result = subprocess.run(['ipconfig'], capture_output=True, text=True, timeout=10)

            current_ip = None
            current_mask = None

            for line in result.stdout.split('\n'):
                line = line.strip()

                if 'IPv4 Address' in line or 'IPv4-Adresse' in line:
                    parts = line.split(':')
                    if len(parts) >= 2:
                        ip_str = parts[-1].strip().replace('(Preferred)', '').strip()
                        try:
                            current_ip = ipaddress.ip_address(ip_str)
                        except ValueError:
                            continue

                if 'Subnet Mask' in line or 'Subnetzmaske' in line:
                    parts = line.split(':')
                    if len(parts) >= 2:
                        mask_str = parts[-1].strip()
                        try:
                            mask = ipaddress.ip_address(mask_str)
                            prefix = bin(int(mask)).count('1')
                            current_mask = prefix
                        except ValueError:
                            continue

                if current_ip and current_mask:
                    if not current_ip.is_loopback and not current_ip.is_link_local:
                        network = ipaddress.ip_network(f"{current_ip}/{current_mask}", strict=False)
                        return str(network)
        else:
            result = subprocess.run(['ip', '-o', '-f', 'inet', 'addr', 'show'],
                                   capture_output=True, text=True, timeout=10)
            for line in result.stdout.split('\n'):
                parts = line.split()
                if len(parts) >= 4:
                    ip_cidr = parts[3]
                    try:
                        interface = ipaddress.ip_interface(ip_cidr)
                        if not interface.ip.is_loopback and not interface.ip.is_link_local:
                            return str(interface.network)
                    except ValueError:
                        continue
    except Exception as e:
        print(f"  ERROR: Cannot detect network range: {e}")

    return None


def ping_host(ip, timeout=1):
    """Check if host responds to ping"""
    param = '-n' if platform.system().lower() == 'windows' else '-c'
    timeout_param = '-w' if platform.system().lower() == 'windows' else '-W'
    timeout_val = str(timeout * 1000) if platform.system().lower() == 'windows' else str(timeout)

    try:
        result = subprocess.run(
            ['ping', param, '1', timeout_param, timeout_val, str(ip)],
            capture_output=True,
            timeout=timeout + 2
        )
        return result.returncode == 0
    except Exception:
        return False


def ensure_baseline_devices():
    """
    Ensure router and host PC are always in the database as online
    This is NON-NEGOTIABLE - these devices MUST exist if the system is running
    """
    print("="*70)
    print("  Smart Network Discovery - Baseline Device Detection")
    print("="*70)
    print()

    baseline_count = 0

    # 1. Detect and ensure HOST PC
    print("[1/2] Detecting host machine (where SwatchMonitor runs)...")
    host_info = get_host_info()

    if host_info:
        print(f"  ✓ Host detected:")
        print(f"      IP: {host_info['ip']}")
        print(f"      Hostname: {host_info['hostname']}")
        print(f"      Type: {host_info['type']}")

        # Add or update host in database
        try:
            execute_query("""
                INSERT INTO devices
                (ip_address, name, device_type, status, sys_name, discovery_source, last_seen, created_at)
                VALUES (%s, %s, %s, 'online', %s, 'baseline', NOW(), NOW())
                ON DUPLICATE KEY UPDATE
                    status = 'online',
                    name = %s,
                    device_type = %s,
                    sys_name = %s,
                    last_seen = NOW(),
                    updated_at = NOW()
            """, (
                host_info['ip'],
                f"Host PC ({host_info['hostname']})",
                'workstation',
                host_info['hostname'],
                f"Host PC ({host_info['hostname']})",
                'workstation',
                host_info['hostname']
            ), fetch=False)
            print(f"  ✓ Host PC registered as ONLINE")
            baseline_count += 1
        except Exception as e:
            print(f"  ✗ ERROR adding host: {e}")
    else:
        print(f"  ✗ CRITICAL: Cannot detect host machine!")

    print()

    # 2. Detect and ensure ROUTER/GATEWAY
    print("[2/2] Detecting default gateway (router)...")
    gateway_info = get_gateway_info()

    if gateway_info:
        print(f"  ✓ Gateway detected:")
        print(f"      IP: {gateway_info['ip']}")
        print(f"      Type: {gateway_info['type']}")

        # Verify router is reachable
        is_reachable = ping_host(gateway_info['ip'], timeout=2)
        status = 'online' if is_reachable else 'verified'

        print(f"      Reachability: {'ONLINE' if is_reachable else 'Not responding to ping'}")

        # Add or update router in database
        try:
            execute_query("""
                INSERT INTO devices
                (ip_address, name, device_type, status, sys_name, discovery_source, last_seen, created_at)
                VALUES (%s, %s, %s, %s, %s, 'baseline', NOW(), NOW())
                ON DUPLICATE KEY UPDATE
                    status = %s,
                    name = %s,
                    device_type = 'router',
                    sys_name = %s,
                    last_seen = NOW(),
                    updated_at = NOW()
            """, (
                gateway_info['ip'],
                gateway_info['name'],
                'router',
                status,
                gateway_info['name'],
                status,
                gateway_info['name'],
                gateway_info['name']
            ), fetch=False)
            print(f"  ✓ Router registered as {status.upper()}")
            baseline_count += 1
        except Exception as e:
            print(f"  ✗ ERROR adding router: {e}")
    else:
        print(f"  ✗ WARNING: Cannot detect default gateway!")

    print()
    print("="*70)
    print(f"  Baseline Detection Complete: {baseline_count}/2 devices")
    print("="*70)
    print()

    return baseline_count >= 2


def quick_network_scan():
    """
    Quick scan for other devices on the network
    Uses ARP table for instant results
    """
    print("[3/3] Quick scan for additional devices...")

    network_range = get_network_range()
    if not network_range:
        print("  Cannot determine network range, skipping scan")
        return 0

    print(f"  Network range: {network_range}")

    # Get existing IPs
    existing = execute_query("SELECT ip_address FROM devices")
    existing_ips = set(row['ip_address'] for row in existing) if existing else set()

    new_devices = 0

    try:
        # Read ARP table
        if platform.system().lower() == 'windows':
            result = subprocess.run(['arp', '-a'], capture_output=True, text=True, timeout=10)
            network = ipaddress.ip_network(network_range, strict=False)

            for line in result.stdout.split('\n'):
                parts = line.split()
                if len(parts) >= 2:
                    try:
                        ip = ipaddress.ip_address(parts[0])
                        if ip in network and str(ip) not in existing_ips:
                            # Add as pending for verification
                            execute_query("""
                                INSERT INTO devices (ip_address, status, discovery_source, created_at)
                                VALUES (%s, 'pending', 'arp_scan', NOW())
                                ON DUPLICATE KEY UPDATE updated_at = NOW()
                            """, (str(ip),), fetch=False)
                            print(f"  Found new device: {ip} (pending verification)")
                            new_devices += 1
                    except ValueError:
                        continue
    except Exception as e:
        print(f"  Warning: ARP scan failed: {e}")

    if new_devices > 0:
        print(f"  ✓ Found {new_devices} new device(s) - marked as pending")
    else:
        print(f"  No new devices found in ARP table")

    return new_devices


def continuous_discovery_loop(interval_seconds=60):
    """
    Run continuous discovery every N seconds
    Ensures router and host are always marked online
    """
    print()
    print("="*70)
    print("  Starting Continuous Discovery Loop")
    print(f"  Monitoring every {interval_seconds} seconds")
    print("  Press Ctrl+C to stop")
    print("="*70)
    print()

    cycle = 0

    try:
        while True:
            cycle += 1
            timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

            print(f"\n[Cycle {cycle}] {timestamp}")
            print("-" * 70)

            # Always ensure baseline devices
            ensure_baseline_devices()

            # Quick scan for new devices
            quick_network_scan()

            # Update device statuses
            update_device_statuses()

            print(f"\n  Next scan in {interval_seconds} seconds...")
            print("-" * 70)

            time.sleep(interval_seconds)

    except KeyboardInterrupt:
        print("\n\n  Discovery loop stopped by user.")
        print("="*70)


def update_device_statuses():
    """Update device statuses - mark unresponsive devices as offline"""
    try:
        # Get all online/verified devices
        devices = execute_query("""
            SELECT id, ip_address, device_type, discovery_source
            FROM devices
            WHERE status IN ('online', 'verified')
        """)

        if not devices:
            return

        # Get baseline IPs (host and gateway) - these should NEVER be marked offline
        host_info = get_host_info()
        gateway_info = get_gateway_info()
        baseline_ips = set()
        if host_info:
            baseline_ips.add(host_info['ip'])
        if gateway_info:
            baseline_ips.add(gateway_info['ip'])

        offline_count = 0

        for device in devices:
            ip = device['ip_address']

            # NEVER mark baseline devices as offline
            if ip in baseline_ips:
                continue

            # Quick ping check
            if not ping_host(ip, timeout=1):
                # Mark as offline
                execute_query("""
                    UPDATE devices
                    SET status = 'offline', updated_at = NOW()
                    WHERE id = %s
                """, (device['id'],), fetch=False)
                offline_count += 1

        if offline_count > 0:
            print(f"  Marked {offline_count} device(s) as offline")

    except Exception as e:
        print(f"  Error updating statuses: {e}")


def main():
    """Main entry point"""
    if len(sys.argv) > 1:
        if sys.argv[1] in ['-h', '--help', 'help']:
            print("Smart Network Discovery")
            print()
            print("Usage:")
            print("  python smart_discovery.py              # Run once")
            print("  python smart_discovery.py --loop       # Continuous mode (60s)")
            print("  python smart_discovery.py --loop 30    # Continuous mode (30s)")
            print()
            print("This script ensures:")
            print("  1. Host PC is always registered as ONLINE")
            print("  2. Router/Gateway is always registered")
            print("  3. Network range is auto-detected")
            print("  4. Additional devices are discovered via ARP")
            return

        if sys.argv[1] == '--loop':
            interval = 60
            if len(sys.argv) > 2:
                try:
                    interval = int(sys.argv[2])
                except ValueError:
                    print("Invalid interval, using 60 seconds")

            # Initial scan
            ensure_baseline_devices()
            quick_network_scan()

            # Start loop
            continuous_discovery_loop(interval)
            return

    # Single run
    ensure_baseline_devices()
    quick_network_scan()

    print()
    print("✓ Discovery complete!")
    print()
    print("Next steps:")
    print("  1. Run 'python device_verifier.py' to verify devices via SNMP")
    print("  2. Or use '--loop' flag for continuous monitoring")
    print()


if __name__ == "__main__":
    main()
