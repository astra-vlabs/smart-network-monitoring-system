"""Network Discovery - Discovers devices on a subnet and adds them as pending candidates"""

import os
import sys
import subprocess
import platform
import ipaddress
import socket
import concurrent.futures
from dotenv import load_dotenv

# Add parent directory to path for imports
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from db.database import execute_query

load_dotenv(os.path.join(os.path.dirname(__file__), '..', '.env'))


def get_local_subnets():
    """Auto-detect local network subnets from network interfaces"""
    subnets = []

    try:
        if platform.system().lower() == 'windows':
            # Run ipconfig to get network info
            result = subprocess.run(['ipconfig'], capture_output=True, text=True, timeout=10)

            current_ip = None
            current_mask = None

            for line in result.stdout.split('\n'):
                line = line.strip()

                # Look for IPv4 Address
                if 'IPv4 Address' in line or 'IPv4-Adresse' in line:
                    parts = line.split(':')
                    if len(parts) >= 2:
                        ip_str = parts[-1].strip().replace('(Preferred)', '').strip()
                        try:
                            current_ip = ipaddress.ip_address(ip_str)
                        except ValueError:
                            continue

                # Look for Subnet Mask
                if 'Subnet Mask' in line or 'Subnetzmaske' in line:
                    parts = line.split(':')
                    if len(parts) >= 2:
                        mask_str = parts[-1].strip()
                        try:
                            # Convert mask to prefix length
                            mask = ipaddress.ip_address(mask_str)
                            prefix = bin(int(mask)).count('1')
                            current_mask = prefix
                        except ValueError:
                            continue

                # If we have both IP and mask, create subnet
                if current_ip and current_mask:
                    if not current_ip.is_loopback and not current_ip.is_link_local:
                        network = ipaddress.ip_network(f"{current_ip}/{current_mask}", strict=False)
                        subnets.append({
                            'subnet': str(network),
                            'ip': str(current_ip),
                            'interface': 'auto-detected'
                        })
                    current_ip = None
                    current_mask = None
        else:
            # Linux/Mac - use ip command or ifconfig
            try:
                result = subprocess.run(['ip', '-o', '-f', 'inet', 'addr', 'show'],
                                       capture_output=True, text=True, timeout=10)
                for line in result.stdout.split('\n'):
                    parts = line.split()
                    if len(parts) >= 4:
                        ip_cidr = parts[3]
                        try:
                            interface = ipaddress.ip_interface(ip_cidr)
                            if not interface.ip.is_loopback and not interface.ip.is_link_local:
                                subnets.append({
                                    'subnet': str(interface.network),
                                    'ip': str(interface.ip),
                                    'interface': parts[1]
                                })
                        except ValueError:
                            continue
            except FileNotFoundError:
                # Fallback to ifconfig
                pass

    except Exception as e:
        print(f"  Warning: Could not auto-detect subnet: {e}")

    return subnets


def get_local_ip():
    """Get the local machine's IP address using multiple methods"""
    # Method 1: Socket route detection (most reliable for active network)
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.settimeout(2)
        s.connect(("8.8.8.8", 80))
        local_ip = s.getsockname()[0]
        s.close()
        if local_ip and not local_ip.startswith('127.'):
            return local_ip
    except Exception:
        pass

    # Method 2: Get from hostname (fallback)
    try:
        hostname = socket.gethostname()
        local_ip = socket.gethostbyname(hostname)
        if local_ip and not local_ip.startswith('127.'):
            return local_ip
    except Exception:
        pass

    # Method 3: Parse ipconfig (Windows fallback)
    if platform.system().lower() == 'windows':
        try:
            result = subprocess.run(['ipconfig'], capture_output=True, text=True, timeout=10)
            for line in result.stdout.split('\n'):
                if 'IPv4 Address' in line or 'IPv4-Adresse' in line:
                    parts = line.split(':')
                    if len(parts) >= 2:
                        ip_str = parts[-1].strip().replace('(Preferred)', '').strip()
                        if ip_str and not ip_str.startswith('127.'):
                            try:
                                ipaddress.ip_address(ip_str)
                                return ip_str
                            except ValueError:
                                continue
        except Exception:
            pass

    return None


# Common ports to check for device discovery
DISCOVERY_PORTS = [
    161,   # SNMP
    22,    # SSH
    23,    # Telnet
    80,    # HTTP
    443,   # HTTPS
    8080,  # HTTP Alt
    3389,  # RDP
]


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


def check_tcp_port(ip, port, timeout=0.5):
    """Check if a TCP port is open on the host"""
    try:
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.settimeout(timeout)
        result = sock.connect_ex((str(ip), port))
        sock.close()
        return result == 0
    except Exception:
        return False


def check_host_tcp(ip, timeout=0.5):
    """Check if host has any common ports open"""
    for port in DISCOVERY_PORTS:
        if check_tcp_port(ip, port, timeout):
            return True
    return False


def get_arp_table():
    """Get IP addresses from the local ARP table (already known to be reachable)"""
    arp_ips = set()
    try:
        if platform.system().lower() == 'windows':
            result = subprocess.run(['arp', '-a'], capture_output=True, text=True, timeout=10)
            for line in result.stdout.split('\n'):
                parts = line.split()
                if len(parts) >= 2:
                    try:
                        ip = ipaddress.ip_address(parts[0])
                        if not ip.is_loopback and not ip.is_link_local:
                            arp_ips.add(str(ip))
                    except ValueError:
                        continue
        else:
            result = subprocess.run(['arp', '-n'], capture_output=True, text=True, timeout=10)
            for line in result.stdout.split('\n'):
                parts = line.split()
                if len(parts) >= 3:
                    try:
                        ip = ipaddress.ip_address(parts[0])
                        if not ip.is_loopback and not ip.is_link_local:
                            arp_ips.add(str(ip))
                    except ValueError:
                        continue
    except Exception as e:
        print(f"  Warning: Could not read ARP table: {e}")
    return arp_ips


def discover_host(ip, use_tcp=True):
    """Try multiple methods to discover if host is alive"""
    # Method 1: ICMP Ping
    if ping_host(ip, timeout=1):
        return True, 'icmp'

    # Method 2: TCP port scan (if enabled)
    if use_tcp and check_host_tcp(ip, timeout=0.5):
        return True, 'tcp'

    return False, None


def get_existing_ips():
    """Get all IP addresses already in the database"""
    result = execute_query("SELECT ip_address FROM devices")
    return set(row['ip_address'] for row in result) if result else set()


def add_discovered_device(ip_address, discovery_source):
    """Add a discovered device as a pending candidate"""
    try:
        execute_query(
            """INSERT INTO devices (ip_address, status, discovery_source, created_at)
               VALUES (%s, 'pending', %s, NOW())
               ON DUPLICATE KEY UPDATE updated_at = NOW()""",
            (ip_address, discovery_source),
            fetch=False
        )
        return True
    except Exception as e:
        print(f"  Error adding {ip_address}: {e}")
        return False


def get_default_gateway():
    """Get the default gateway IP address"""
    try:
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
                                return gw
                            except ValueError:
                                continue
        else:
            result = subprocess.run(['ip', 'route', 'show', 'default'],
                                   capture_output=True, text=True, timeout=10)
            parts = result.stdout.split()
            if 'via' in parts:
                idx = parts.index('via') + 1
                if idx < len(parts):
                    return parts[idx]
    except Exception:
        pass
    return None


def warm_arp_cache(network, gateway=None):
    """Ping a few addresses to populate the ARP cache"""
    print("  Warming up ARP cache...")

    targets = []
    if gateway:
        targets.append(gateway)

    # Add first and last few IPs of the network
    hosts = list(network.hosts())
    if hosts:
        targets.extend([str(hosts[0]), str(hosts[-1])])
        if len(hosts) > 10:
            targets.append(str(hosts[len(hosts)//2]))

    for ip in targets[:5]:
        try:
            ping_host(ip, timeout=1)
        except Exception:
            pass


def discover_subnet(subnet_cidr, max_workers=50, use_tcp=True):
    """
    Discover devices on a subnet using multiple methods:
    1. Local machine (always included if in subnet)
    2. Default gateway (always included if reachable)
    3. ARP table (instant - devices already known)
    4. ICMP ping (standard method)
    5. TCP port scan (fallback for devices that block ICMP)

    Only discovers hosts that respond - never creates fake devices.
    """
    print(f"\nDiscovering devices on {subnet_cidr}...")
    print(f"Methods: Local + Gateway + ARP + ICMP" + (" + TCP" if use_tcp else ""))
    if use_tcp:
        print(f"TCP ports: {DISCOVERY_PORTS}")

    try:
        network = ipaddress.ip_network(subnet_cidr, strict=False)
    except ValueError as e:
        print(f"Invalid subnet: {e}")
        return []

    # Get existing IPs to skip
    existing_ips = get_existing_ips()
    print(f"Excluding {len(existing_ips)} existing device(s) from database")

    discovered = {}  # ip -> discovery_method

    # Step 0: Always include local machine if in subnet
    local_ip = get_local_ip()
    print(f"\n[Local] Your machine IP: {local_ip if local_ip else 'UNKNOWN'}")
    if local_ip:
        try:
            if ipaddress.ip_address(local_ip) in network:
                if local_ip in existing_ips:
                    print(f"  (Already in database, skipping)")
                else:
                    discovered[local_ip] = 'local'
                    print(f"  Will be added to discovery list")
            else:
                print(f"  WARNING: Local IP {local_ip} is NOT in scan subnet {subnet_cidr}")
        except ValueError as e:
            print(f"  WARNING: Invalid IP format: {e}")

    # Step 1: Check default gateway
    gateway = get_default_gateway()
    if gateway:
        print(f"[Gateway] Default gateway: {gateway}")
        try:
            if ipaddress.ip_address(gateway) in network and gateway not in existing_ips:
                if gateway not in discovered:
                    # Verify gateway is reachable
                    if ping_host(gateway, timeout=2) or check_host_tcp(gateway, timeout=1):
                        discovered[gateway] = 'gateway'
                        print(f"  Gateway is reachable!")
                    else:
                        print(f"  Gateway not responding to ping (may be blocking ICMP)")
        except ValueError:
            pass

    # Step 2: Warm up ARP cache by pinging gateway
    warm_arp_cache(network, gateway)

    # Step 3: Check ARP table
    print(f"\n[1/2] Checking ARP table for known hosts...")
    arp_ips = get_arp_table()
    for ip in arp_ips:
        try:
            if ipaddress.ip_address(ip) in network and ip not in existing_ips and ip not in discovered:
                discovered[ip] = 'arp'
                print(f"  Found in ARP: {ip}")
        except ValueError:
            continue
    print(f"  Found {len([v for v in discovered.values() if v == 'arp'])} device(s) in ARP table")

    # Get all host IPs (excluding network and broadcast)
    all_hosts = list(network.hosts())
    hosts_to_scan = [str(ip) for ip in all_hosts if str(ip) not in existing_ips and str(ip) not in discovered]

    print(f"\n[2/2] Scanning {len(hosts_to_scan)} IP addresses (ICMP" + (" + TCP)..." if use_tcp else ")..."))

    # Parallel scanning with multiple methods
    scanned = 0
    with concurrent.futures.ThreadPoolExecutor(max_workers=max_workers) as executor:
        future_to_ip = {executor.submit(discover_host, ip, use_tcp): ip for ip in hosts_to_scan}

        for future in concurrent.futures.as_completed(future_to_ip):
            ip = future_to_ip[future]
            scanned += 1
            try:
                found, method = future.result()
                if found:
                    discovered[ip] = method
                    print(f"  [{scanned}/{len(hosts_to_scan)}] Found ({method}): {ip}")
            except Exception:
                pass

            # Progress indicator every 50 hosts
            if scanned % 50 == 0:
                print(f"  Progress: {scanned}/{len(hosts_to_scan)} scanned, {len(discovered)} total found")

    print(f"\n{'='*50}")
    print(f"Discovery complete!")
    print(f"  Total found: {len(discovered)} device(s)")

    # Summary by method
    methods = {}
    for ip, method in discovered.items():
        methods[method] = methods.get(method, 0) + 1
    for method, count in sorted(methods.items()):
        print(f"  - via {method.upper()}: {count}")

    return list(discovered.keys())


def add_discovered_devices(ip_list, discovery_source='icmp_scan'):
    """Add discovered IPs to database as pending devices"""
    added = 0
    for ip in ip_list:
        if add_discovered_device(ip, discovery_source):
            added += 1
            print(f"  Added as pending: {ip}")

    return added


def run_discovery(subnet_cidr, auto_add=True, use_tcp=True):
    """Run full discovery process"""
    print("=" * 50)
    print("Smart Network Monitor - Network Discovery")
    print("=" * 50)
    print(f"Target subnet: {subnet_cidr}")
    print(f"Auto-add to database: {auto_add}")
    print(f"TCP port scanning: {'enabled' if use_tcp else 'disabled'}")
    print()
    print("Discovery methods used:")
    print("  1. ARP table - instant check for known hosts")
    print("  2. ICMP ping - standard ping sweep")
    if use_tcp:
        print("  3. TCP ports - fallback for hosts blocking ICMP")
    print()
    print("NOTE: Discovered devices are added as 'pending' status.")
    print("      Run device_verifier.py to verify them via SNMP.")

    # Discover
    discovered = discover_subnet(subnet_cidr, use_tcp=use_tcp)

    if not discovered:
        print("\nNo new devices discovered.")
        return

    # Add to database
    if auto_add:
        print(f"\nAdding {len(discovered)} device(s) to database...")
        added = add_discovered_devices(discovered, 'icmp_scan')
        print(f"\nAdded {added} pending device(s).")
        print("\nNext step: Run 'python device_verifier.py' to verify via SNMP.")
    else:
        print("\nDiscovered IPs (not added to database):")
        for ip in sorted(discovered, key=lambda x: ipaddress.ip_address(x)):
            print(f"  {ip}")


def main():
    """Main entry point"""
    # Handle help first
    if len(sys.argv) >= 2 and sys.argv[1] in ['-h', '--help', 'help']:
        print("Usage: python network_discovery.py [subnet] [options]")
        print()
        print("If no subnet is specified, it will be auto-detected from your network.")
        print()
        print("Examples:")
        print("  python network_discovery.py                    # Auto-detect subnet")
        print("  python network_discovery.py 192.168.1.0/24     # Specify subnet")
        print("  python network_discovery.py --no-add           # Auto-detect, dry run")
        print("  python network_discovery.py 10.0.0.0/24 --no-tcp")
        print()
        print("Options:")
        print("  --no-add    Don't add discovered devices to database (dry run)")
        print("  --no-tcp    Disable TCP port scanning (faster, but may miss devices)")
        print()
        print("Discovery Methods:")
        print("  1. ARP table  - Checks local ARP cache for known hosts (instant)")
        print("  2. ICMP ping  - Standard ping sweep")
        print("  3. TCP ports  - Checks common ports (SNMP, SSH, HTTP, etc.)")
        print()
        print("TIP: If no devices found, try running as Administrator")
        return

    auto_add = '--no-add' not in sys.argv
    use_tcp = '--no-tcp' not in sys.argv

    # Check if subnet was provided or should auto-detect
    subnet = None
    for arg in sys.argv[1:]:
        if not arg.startswith('--'):
            subnet = arg
            break

    if subnet is None:
        # Auto-detect subnet
        print("=" * 50)
        print("Auto-detecting network...")
        print("=" * 50)

        # First, get local IP (most reliable method)
        local_ip = get_local_ip()
        if local_ip:
            print(f"  Your IP address: {local_ip}")
        else:
            print("  WARNING: Could not detect local IP address")

        # Try to get full subnet info from ipconfig
        subnets = get_local_subnets()

        if subnets:
            if len(subnets) == 1:
                subnet = subnets[0]['subnet']
                print(f"  Detected subnet: {subnet}")
            else:
                # Multiple networks - auto-select the one matching local_ip, or first one
                print(f"  Multiple networks detected:")
                selected = None
                for s in subnets:
                    marker = ""
                    if local_ip and s['ip'] == local_ip:
                        selected = s['subnet']
                        marker = " <-- active"
                    print(f"    - {s['subnet']} (IP: {s['ip']}){marker}")

                if selected:
                    subnet = selected
                else:
                    subnet = subnets[0]['subnet']
                print(f"  Using: {subnet}")
        elif local_ip:
            # Fallback: Use local IP with /24 assumption
            print(f"  Could not detect subnet mask, assuming /24")
            try:
                network = ipaddress.ip_network(f"{local_ip}/24", strict=False)
                subnet = str(network)
                print(f"  Using subnet: {subnet}")
            except ValueError as e:
                print(f"  ERROR: Invalid IP address: {e}")
                return
        else:
            print("\nERROR: Could not auto-detect network.")
            print("Please specify subnet manually:")
            print("  python network_discovery.py 192.168.1.0/24")
            return

        print()

    run_discovery(subnet, auto_add, use_tcp)


if __name__ == "__main__":
    main()
