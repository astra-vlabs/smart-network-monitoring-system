"""
Robust Network Discovery - Router-Grade Device Detection
Uses multiple discovery methods to match router accuracy:
1. ARP table/neighbor cache (most reliable)
2. Active ARP sweep
3. Nmap integration (optional)
4. MAC-based device tracking
5. Smart hostname resolution
"""

import os
import sys
import subprocess
import platform
import ipaddress
import socket
import time
import re
from datetime import datetime
from collections import defaultdict
from dotenv import load_dotenv

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
from db.database import execute_query

load_dotenv(os.path.join(os.path.dirname(__file__), '..', '.env'))

# MAC OUI Database (top vendors for quick lookup)
MAC_VENDORS = {
    '00:50:56': 'VMware',
    '00:0C:29': 'VMware',
    '00:1C:42': 'Parallels',
    '08:00:27': 'VirtualBox',
    '00:15:5D': 'Microsoft Hyper-V',
    '00:16:3E': 'Xen',
    'DC:A6:32': 'Raspberry Pi',
    'B8:27:EB': 'Raspberry Pi',
    'E4:5F:01': 'Raspberry Pi',
    '28:CD:C1': 'Raspberry Pi',
    'D8:3A:DD': 'Mi/Xiaomi',
    '34:CE:00': 'Xiaomi',
    '64:09:80': 'Xiaomi',
    '18:F0:E4': 'Samsung',
    '00:1F:C6': 'Samsung',
    '84:25:DB': 'Samsung',
    'A4:C1:38': 'Samsung',
    'F4:B5:49': 'Apple',
    '00:CD:FE': 'Apple',
    '14:7D:DA': 'Apple',
    '90:9C:4A': 'Apple',
    'A8:66:7F': 'Apple',
    'BC:D0:74': 'Apple',
    '10:DD:B1': 'Apple',
    '98:01:A7': 'Apple',
    '50:C7:BF': 'TP-Link',
    '14:CF:92': 'TP-Link',
    '00:27:22': 'TP-Link',
}


def get_network_info():
    """Get host IP, subnet mask, and default gateway"""
    info = {
        'host_ip': None,
        'subnet_mask': None,
        'gateway': None,
        'network': None
    }

    try:
        # Get host IP
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.settimeout(2)
        s.connect(("8.8.8.8", 80))
        info['host_ip'] = s.getsockname()[0]
        s.close()

        if platform.system().lower() == 'windows':
            result = subprocess.run(['ipconfig'], capture_output=True, text=True, timeout=10)

            current_interface_has_ip = False

            for line in result.stdout.split('\n'):
                line = line.strip()

                # Check if this line has our IP
                if 'IPv4 Address' in line or 'IPv4-Adresse' in line:
                    if info['host_ip'] in line:
                        current_interface_has_ip = True

                # If we're on the right interface, capture subnet and gateway
                if current_interface_has_ip:
                    if 'Subnet Mask' in line or 'Subnetzmaske' in line:
                        parts = line.split(':')
                        if len(parts) >= 2:
                            mask_str = parts[-1].strip()
                            try:
                                mask = ipaddress.ip_address(mask_str)
                                prefix = bin(int(mask)).count('1')
                                info['subnet_mask'] = prefix

                                # Calculate network
                                network = ipaddress.ip_network(f"{info['host_ip']}/{prefix}", strict=False)
                                info['network'] = str(network)
                            except ValueError:
                                pass

                    if 'Default Gateway' in line or 'Standardgateway' in line:
                        parts = line.split(':')
                        if len(parts) >= 2:
                            gw = parts[-1].strip()
                            if gw:
                                try:
                                    ipaddress.ip_address(gw)
                                    info['gateway'] = gw
                                    current_interface_has_ip = False  # Done with this interface
                                except ValueError:
                                    pass
        else:
            # Linux/Mac
            result = subprocess.run(['ip', '-o', '-f', 'inet', 'addr', 'show'],
                                   capture_output=True, text=True, timeout=10)
            for line in result.stdout.split('\n'):
                if info['host_ip'] in line:
                    parts = line.split()
                    for part in parts:
                        if '/' in part and info['host_ip'] in part:
                            interface = ipaddress.ip_interface(part)
                            info['subnet_mask'] = interface.network.prefixlen
                            info['network'] = str(interface.network)

            # Get gateway
            result = subprocess.run(['ip', 'route', 'show', 'default'],
                                   capture_output=True, text=True, timeout=10)
            parts = result.stdout.split()
            if 'via' in parts:
                idx = parts.index('via') + 1
                if idx < len(parts):
                    info['gateway'] = parts[idx]

    except Exception as e:
        print(f"  Error getting network info: {e}")

    return info


def get_arp_table():
    """
    Parse ARP table to get IP -> MAC mappings
    This is the MOST RELIABLE source for discovering active devices
    """
    arp_devices = {}

    try:
        if platform.system().lower() == 'windows':
            result = subprocess.run(['arp', '-a'], capture_output=True, text=True, timeout=10)

            for line in result.stdout.split('\n'):
                # Match lines like: 192.168.18.4      86-f4-9c-b5-05-eb     dynamic
                match = re.search(r'(\d+\.\d+\.\d+\.\d+)\s+([0-9a-fA-F\-]{17})', line)
                if match:
                    ip = match.group(1)
                    mac = match.group(2).replace('-', ':').upper()

                    # Skip invalid MACs
                    if mac == 'FF:FF:FF:FF:FF:FF' or mac.startswith('00:00:00'):
                        continue

                    arp_devices[mac] = {
                        'ip': ip,
                        'mac': mac,
                        'method': 'arp_table',
                        'last_seen': datetime.now().isoformat()
                    }
        else:
            # Linux/Mac
            result = subprocess.run(['arp', '-n'], capture_output=True, text=True, timeout=10)
            for line in result.stdout.split('\n'):
                match = re.search(r'(\d+\.\d+\.\d+\.\d+).*?([0-9a-fA-F:]{17})', line)
                if match:
                    ip = match.group(1)
                    mac = match.group(2).upper()

                    if mac == 'FF:FF:FF:FF:FF:FF' or mac.startswith('00:00:00'):
                        continue

                    arp_devices[mac] = {
                        'ip': ip,
                        'mac': mac,
                        'method': 'arp_table',
                        'last_seen': datetime.now().isoformat()
                    }

    except Exception as e:
        print(f"  Warning: Could not read ARP table: {e}")

    return arp_devices


def perform_arp_scan(network_range):
    """
    Perform active ARP scan using arp-scan (if available) or arping
    Falls back to ping + ARP table refresh if tools not available
    """
    print(f"  [2/4] Active ARP scan on {network_range}...")

    discovered = {}

    # Try arp-scan first (most reliable)
    try:
        if platform.system().lower() == 'windows':
            # Windows: Try to use arp-scan.exe if available
            # Otherwise, force ARP cache refresh by pinging
            print("      Using ping sweep to populate ARP cache...")

            network = ipaddress.ip_network(network_range, strict=False)
            # Ping a sample of IPs to populate ARP cache (not all 254)
            sample_ips = list(network.hosts())[::5]  # Every 5th IP

            for ip in sample_ips[:50]:  # Max 50 probes
                try:
                    subprocess.run(['ping', '-n', '1', '-w', '100', str(ip)],
                                 capture_output=True, timeout=2)
                except:
                    pass

            # Re-read ARP table after pinging
            time.sleep(1)
            discovered = get_arp_table()

        else:
            # Linux/Mac: Try arp-scan
            try:
                result = subprocess.run(['arp-scan', '-l', '-I', 'eth0'],
                                      capture_output=True, text=True, timeout=30)
                for line in result.stdout.split('\n'):
                    match = re.search(r'(\d+\.\d+\.\d+\.\d+)\s+([0-9a-fA-F:]{17})', line)
                    if match:
                        ip = match.group(1)
                        mac = match.group(2).upper()
                        discovered[mac] = {
                            'ip': ip,
                            'mac': mac,
                            'method': 'arp_scan',
                            'last_seen': datetime.now().isoformat()
                        }
            except FileNotFoundError:
                print("      arp-scan not available, using ping sweep")
                # Fallback to ping sweep
                network = ipaddress.ip_network(network_range, strict=False)
                for ip in list(network.hosts())[:50]:
                    try:
                        subprocess.run(['ping', '-c', '1', '-W', '1', str(ip)],
                                     capture_output=True, timeout=2)
                    except:
                        pass
                time.sleep(1)
                discovered = get_arp_table()

    except Exception as e:
        print(f"      ARP scan failed: {e}")

    return discovered


def try_nmap_scan(network_range):
    """
    Use Nmap for advanced discovery (if available)
    Provides: hostnames, OS detection, vendor info
    """
    print(f"  [3/4] Checking for Nmap enhanced discovery...")

    discovered = {}

    try:
        # Check if nmap is available
        result = subprocess.run(['nmap', '--version'], capture_output=True, timeout=5)

        if result.returncode == 0:
            print(f"      Nmap found! Running host discovery scan...")

            # Quick host discovery (-sn = no port scan, just host discovery)
            result = subprocess.run(
                ['nmap', '-sn', '-T4', '--min-rate', '1000', network_range],
                capture_output=True, text=True, timeout=60
            )

            current_ip = None
            current_mac = None
            current_hostname = None
            current_vendor = None

            for line in result.stdout.split('\n'):
                # Parse Nmap output
                if 'Nmap scan report for' in line:
                    match = re.search(r'for ([^\s]+) \((\d+\.\d+\.\d+\.\d+)\)', line)
                    if match:
                        current_hostname = match.group(1)
                        current_ip = match.group(2)
                    else:
                        match = re.search(r'for (\d+\.\d+\.\d+\.\d+)', line)
                        if match:
                            current_ip = match.group(1)
                            current_hostname = None

                elif 'MAC Address:' in line:
                    match = re.search(r'MAC Address: ([0-9A-F:]{17})\s*\((.*?)\)', line)
                    if match:
                        current_mac = match.group(1)
                        current_vendor = match.group(2)

                        if current_mac and current_ip:
                            discovered[current_mac] = {
                                'ip': current_ip,
                                'mac': current_mac,
                                'hostname': current_hostname,
                                'vendor': current_vendor,
                                'method': 'nmap',
                                'last_seen': datetime.now().isoformat()
                            }

            print(f"      Nmap discovered {len(discovered)} devices")
        else:
            print("      Nmap not available (optional)")

    except FileNotFoundError:
        print("      Nmap not installed (optional - install for better discovery)")
    except Exception as e:
        print(f"      Nmap scan failed: {e}")

    return discovered


def resolve_hostname(ip, mac):
    """
    Try multiple methods to get a friendly hostname
    """
    hostname = None

    # Method 1: Reverse DNS
    try:
        hostname = socket.gethostbyaddr(ip)[0]
        if hostname and hostname != ip:
            return hostname
    except:
        pass

    # Method 2: NetBIOS (Windows)
    if platform.system().lower() == 'windows':
        try:
            result = subprocess.run(['nbtstat', '-A', ip],
                                  capture_output=True, text=True, timeout=3)
            for line in result.stdout.split('\n'):
                if '<00>' in line and 'UNIQUE' in line:
                    parts = line.split()
                    if parts:
                        name = parts[0].strip()
                        if name and not name.startswith('<'):
                            return name
        except:
            pass

    # Method 3: mDNS query (if avahi-resolve available on Linux)
    try:
        result = subprocess.run(['avahi-resolve', '-a', ip],
                              capture_output=True, text=True, timeout=3)
        if result.returncode == 0:
            parts = result.stdout.split()
            if len(parts) >= 2:
                return parts[1].rstrip('.')
    except:
        pass

    return None


def get_mac_vendor(mac):
    """Get vendor from MAC OUI"""
    oui = mac[:8].upper()  # First 3 octets
    return MAC_VENDORS.get(oui, None)


def merge_discoveries(sources):
    """
    Merge device info from multiple sources
    MAC address is the primary key (most reliable identifier)
    """
    merged = {}

    for source_name, devices in sources.items():
        for mac, info in devices.items():
            if mac not in merged:
                merged[mac] = info.copy()
                merged[mac]['sources'] = [source_name]
            else:
                # Update with new info
                if 'hostname' in info and info['hostname']:
                    merged[mac]['hostname'] = info['hostname']
                if 'vendor' in info and info['vendor']:
                    merged[mac]['vendor'] = info['vendor']
                if info['ip'] != merged[mac]['ip']:
                    # IP changed (DHCP)
                    merged[mac]['previous_ip'] = merged[mac]['ip']
                    merged[mac]['ip'] = info['ip']

                merged[mac]['sources'].append(source_name)
                merged[mac]['last_seen'] = info['last_seen']

    return merged


def enrich_device_info(devices):
    """Add hostname resolution and vendor lookup"""
    print("  [4/4] Enriching device information...")

    for mac, device in devices.items():
        # Try to get hostname if not already present
        if not device.get('hostname'):
            hostname = resolve_hostname(device['ip'], mac)
            if hostname:
                device['hostname'] = hostname
                print(f"      Resolved {device['ip']} -> {hostname}")

        # Get vendor if not present
        if not device.get('vendor'):
            vendor = get_mac_vendor(mac)
            if vendor:
                device['vendor'] = vendor

    return devices


def update_database(devices, network_info):
    """Update database with discovered devices"""
    print(f"\n  Updating database with {len(devices)} discovered devices...")

    # Ensure baseline devices (host + gateway)
    baseline_updated = 0

    # Add host PC
    if network_info['host_ip']:
        try:
            hostname = socket.gethostname()
            execute_query("""
                INSERT INTO devices
                (ip_address, name, device_type, status, sys_name, discovery_source, last_seen, created_at)
                VALUES (%s, %s, 'workstation', 'online', %s, 'baseline_host', NOW(), NOW())
                ON DUPLICATE KEY UPDATE
                    status = 'online',
                    name = %s,
                    sys_name = %s,
                    last_seen = NOW(),
                    updated_at = NOW()
            """, (
                network_info['host_ip'],
                f"Host PC ({hostname})",
                hostname,
                f"Host PC ({hostname})",
                hostname
            ), fetch=False)
            baseline_updated += 1
        except Exception as e:
            print(f"    Error updating host PC: {e}")

    # Add gateway/router
    if network_info['gateway']:
        try:
            execute_query("""
                INSERT INTO devices
                (ip_address, name, device_type, status, sys_name, discovery_source, last_seen, created_at)
                VALUES (%s, 'Default Gateway', 'router', 'online', 'Gateway', 'baseline_gateway', NOW(), NOW())
                ON DUPLICATE KEY UPDATE
                    status = 'online',
                    device_type = 'router',
                    last_seen = NOW(),
                    updated_at = NOW()
            """, (network_info['gateway'],), fetch=False)
            baseline_updated += 1
        except Exception as e:
            print(f"    Error updating gateway: {e}")

    # Add discovered devices
    added = 0
    updated = 0

    for mac, device in devices.items():
        ip = device['ip']
        hostname = device.get('hostname', '')
        vendor = device.get('vendor', '')
        sources = ', '.join(device.get('sources', []))

        # Skip baseline IPs (already handled)
        if ip in [network_info['host_ip'], network_info['gateway']]:
            continue

        # Skip multicast, broadcast, and special addresses
        try:
            ip_obj = ipaddress.ip_address(ip)
            if ip_obj.is_multicast or ip_obj.is_reserved or ip_obj.is_loopback:
                continue
            # Skip broadcast addresses (e.g., 192.168.18.255)
            if str(ip).endswith('.255'):
                continue
        except ValueError:
            continue

        # Determine device name
        if hostname:
            device_name = hostname
        elif vendor:
            device_name = f"{vendor} Device"
        else:
            device_name = f"Device {ip.split('.')[-1]}"

        # Determine device type from vendor/hostname
        device_type = 'other'
        hostname_lower = hostname.lower() if hostname else ''
        vendor_lower = vendor.lower() if vendor else ''

        if 'iphone' in hostname_lower or 'ipad' in hostname_lower:
            device_type = 'workstation'
        elif 'macbook' in hostname_lower or 'mac-' in hostname_lower:
            device_type = 'workstation'
        elif 'android' in hostname_lower or 'samsung' in vendor_lower or 'xiaomi' in vendor_lower:
            device_type = 'workstation'
        elif 'router' in hostname_lower or 'gateway' in hostname_lower:
            device_type = 'router'
        elif 'switch' in hostname_lower:
            device_type = 'switch'
        elif 'raspberry' in vendor_lower:
            device_type = 'server'

        try:
            result = execute_query("SELECT id FROM devices WHERE ip_address = %s", (ip,))

            if result:
                # Update existing
                execute_query("""
                    UPDATE devices SET
                        name = %s,
                        device_type = %s,
                        status = 'online',
                        sys_name = %s,
                        sys_descr = %s,
                        discovery_source = %s,
                        last_seen = NOW(),
                        updated_at = NOW()
                    WHERE ip_address = %s
                """, (device_name, device_type, hostname, vendor, sources, ip), fetch=False)
                updated += 1
            else:
                # Insert new
                execute_query("""
                    INSERT INTO devices
                    (ip_address, name, device_type, status, sys_name, sys_descr, discovery_source, last_seen, created_at)
                    VALUES (%s, %s, %s, 'online', %s, %s, %s, NOW(), NOW())
                """, (ip, device_name, device_type, hostname, vendor, sources), fetch=False)
                added += 1

            print(f"    [+] {ip:15} | {mac:17} | {device_name[:30]}")

        except Exception as e:
            print(f"    [X] Error adding {ip}: {e}")

    print(f"\n  Summary:")
    print(f"    Baseline devices: {baseline_updated}")
    print(f"    New devices added: {added}")
    print(f"    Existing devices updated: {updated}")
    print(f"    Total active devices: {baseline_updated + len(devices)}")


def robust_discovery():
    """Main robust discovery process"""
    print("="*70)
    print("  Robust Network Discovery - Router-Grade Detection")
    print("="*70)
    print()

    # Get network info
    print("[1/4] Detecting network configuration...")
    network_info = get_network_info()

    if not network_info['network']:
        print("  [X] CRITICAL: Cannot determine network range!")
        return

    print(f"  [+] Host IP: {network_info['host_ip']}")
    print(f"  [+] Network: {network_info['network']}")
    print(f"  [+] Gateway: {network_info['gateway']}")
    print()

    # Discovery phase
    print("[2/4] Multi-method device discovery...")
    print("  [1/4] Reading ARP table (most reliable)...")

    arp_devices = get_arp_table()
    print(f"      Found {len(arp_devices)} devices in ARP table")

    arp_scan_devices = perform_arp_scan(network_info['network'])
    print(f"      Found {len(arp_scan_devices)} devices via ARP scan")

    nmap_devices = try_nmap_scan(network_info['network'])

    # Merge all sources
    print("\n[3/4] Merging discovery results...")
    all_devices = merge_discoveries({
        'arp_table': arp_devices,
        'arp_scan': arp_scan_devices,
        'nmap': nmap_devices
    })

    print(f"  [+] Total unique devices: {len(all_devices)} (by MAC address)")

    # Enrich with hostnames and vendors
    all_devices = enrich_device_info(all_devices)

    # Update database
    print("\n[4/4] Updating device database...")
    update_database(all_devices, network_info)

    print("\n" + "="*70)
    print("  Discovery complete!")
    print("="*70)


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description='Robust Network Discovery - Router-Grade Device Detection')
    parser.add_argument('--loop', type=int, metavar='SECONDS',
                        help='Run continuously, scanning every N seconds (e.g., --loop 60)')
    args = parser.parse_args()

    if args.loop:
        print(f"\n{'='*70}")
        print(f"  CONTINUOUS DISCOVERY MODE - Scanning every {args.loop} seconds")
        print(f"  Press Ctrl+C to stop")
        print(f"{'='*70}\n")

        cycle = 1
        try:
            while True:
                print(f"\n[Cycle {cycle}] {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
                print("-" * 70)
                robust_discovery()
                cycle += 1
                print(f"\n  Next scan in {args.loop} seconds...")
                time.sleep(args.loop)
        except KeyboardInterrupt:
            print("\n\n  Discovery loop stopped by user.")
    else:
        robust_discovery()
