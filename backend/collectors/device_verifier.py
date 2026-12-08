"""Device Verifier - Verifies pending devices via SNMP and updates their status"""

import os
import sys
import time
import subprocess
import platform
from datetime import datetime
from dotenv import load_dotenv

# Add parent directory to path for imports
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from db.database import execute_query, get_cursor

load_dotenv(os.path.join(os.path.dirname(__file__), '..', '.env'))

# SNMP OIDs for device verification
OIDS = {
    'sysName': '1.3.6.1.2.1.1.5.0',
    'sysDescr': '1.3.6.1.2.1.1.1.0',
    'sysUpTime': '1.3.6.1.2.1.1.3.0',
    'sysObjectID': '1.3.6.1.2.1.1.2.0',
}

# Try to import pysnmp (supports both v7.x and older versions)
SNMP_AVAILABLE = False
PYSNMP_V7 = False

try:
    # pysnmp 7.x (pysnmp-lextudio) - v1arch for synchronous SNMPv1/v2c
    from pysnmp.hlapi.v1arch import (
        SnmpDispatcher, CommunityData, UdpTransportTarget,
        ObjectType, ObjectIdentity
    )
    from pysnmp.hlapi.v1arch import get_cmd as getCmd
    SNMP_AVAILABLE = True
    PYSNMP_V7 = True
except ImportError:
    try:
        # pysnmp 4.x/5.x - older API
        from pysnmp.hlapi import (
            SnmpEngine, CommunityData, UdpTransportTarget, ContextData,
            ObjectType, ObjectIdentity, getCmd
        )
        SNMP_AVAILABLE = True
    except ImportError:
        print("Warning: pysnmp not installed. SNMP verification will fail.")

SNMP_TIMEOUT = int(os.getenv('SNMP_TIMEOUT', 5))


def ping_host(ip_address, timeout=2):
    """Check if host is reachable via ping"""
    param = '-n' if platform.system().lower() == 'windows' else '-c'
    timeout_param = '-w' if platform.system().lower() == 'windows' else '-W'

    try:
        result = subprocess.run(
            ['ping', param, '1', timeout_param, str(timeout * 1000 if platform.system().lower() == 'windows' else timeout), ip_address],
            capture_output=True,
            timeout=timeout + 2
        )
        return result.returncode == 0
    except Exception as e:
        return False


def snmp_get(ip, community, oid, port=161, version='v2c'):
    """Perform SNMP GET operation"""
    if not SNMP_AVAILABLE:
        return None, "pysnmp not installed"

    try:
        mp_model = 1 if version == 'v2c' else 0  # 0 for v1, 1 for v2c

        if PYSNMP_V7:
            # pysnmp 7.x API
            snmpDispatcher = SnmpDispatcher()
            try:
                iterator = getCmd(
                    snmpDispatcher,
                    CommunityData(community, mpModel=mp_model),
                    UdpTransportTarget((ip, port), timeout=SNMP_TIMEOUT, retries=2),
                    ObjectType(ObjectIdentity(oid))
                )
                errorIndication, errorStatus, errorIndex, varBinds = next(iterator)
            finally:
                snmpDispatcher.transport_dispatcher.close_dispatcher()
        else:
            # pysnmp 4.x/5.x API
            iterator = getCmd(
                SnmpEngine(),
                CommunityData(community, mpModel=mp_model),
                UdpTransportTarget((ip, port), timeout=SNMP_TIMEOUT, retries=2),
                ContextData(),
                ObjectType(ObjectIdentity(oid))
            )
            errorIndication, errorStatus, errorIndex, varBinds = next(iterator)

        if errorIndication:
            return None, str(errorIndication)

        if errorStatus:
            return None, f"{errorStatus.prettyPrint()} at {errorIndex}"

        for varBind in varBinds:
            value = varBind[1]
            # Convert to string if it's a printable type
            if hasattr(value, 'prettyPrint'):
                return value.prettyPrint(), None
            return str(value), None

        return None, "No data returned"

    except Exception as e:
        return None, str(e)


def verify_device(device):
    """Verify a single device via SNMP"""
    device_id = device['id']
    ip = device['ip_address']
    community = device.get('snmp_community', 'public')
    port = device.get('snmp_port', 161)
    version = device.get('snmp_version', 'v2c')

    print(f"\nVerifying device ID {device_id}: {ip}")

    # Step 1: Ping check (optional, for info)
    ping_ok = ping_host(ip)
    print(f"  Ping: {'OK' if ping_ok else 'Failed'}")

    # Step 2: SNMP verification
    sys_name, err1 = snmp_get(ip, community, OIDS['sysName'], port, version)
    sys_descr, err2 = snmp_get(ip, community, OIDS['sysDescr'], port, version)
    sys_uptime, err3 = snmp_get(ip, community, OIDS['sysUpTime'], port, version)

    now = datetime.utcnow()

    if sys_uptime is not None:
        # SNMP successful - device is verified
        print(f"  SNMP: OK")
        print(f"    sysName: {sys_name}")
        print(f"    sysDescr: {sys_descr[:80] if sys_descr else 'N/A'}...")
        print(f"    sysUpTime: {sys_uptime}")

        # Update device as verified
        update_query = """
            UPDATE devices SET
                status = 'verified',
                sys_name = %s,
                sys_descr = %s,
                last_seen = %s,
                verified_at = %s,
                last_error = NULL
        """
        params = [sys_name, sys_descr, now, now]

        # Update name if empty, using sysName
        if not device.get('name') and sys_name:
            update_query += ", name = %s"
            params.append(sys_name)

        update_query += " WHERE id = %s"
        params.append(device_id)

        execute_query(update_query, params, fetch=False)
        print(f"  Status: VERIFIED")
        return True

    else:
        # SNMP failed
        error_msg = err1 or err2 or err3 or "SNMP timeout"
        print(f"  SNMP: Failed - {error_msg}")

        # Fallback: If ping succeeds, mark as online (without SNMP data)
        if ping_ok:
            print(f"  Fallback: Device responds to ping - marking as ONLINE")

            # Determine device type/name from discovery source or IP
            device_name = device.get('name') or f"Device-{ip.replace('.', '-')}"
            device_descr = "Non-SNMP device (verified via ping)"

            execute_query(
                """UPDATE devices SET
                   status = 'online',
                   sys_name = %s,
                   sys_descr = %s,
                   last_seen = %s,
                   verified_at = %s,
                   last_error = %s
                   WHERE id = %s""",
                (device_name, device_descr, now, now, "SNMP unavailable - using ping", device_id),
                fetch=False
            )
            print(f"  Status: ONLINE (ping-verified, no SNMP)")
            return True
        else:
            # Both SNMP and ping failed - device is unreachable
            execute_query(
                """UPDATE devices SET
                   last_error = %s,
                   updated_at = NOW()
                   WHERE id = %s""",
                (f"Unreachable: {error_msg}", device_id),
                fetch=False
            )
            print(f"  Status: Still PENDING (device unreachable)")
            return False


def get_pending_devices():
    """Get all devices with pending status"""
    return execute_query(
        "SELECT * FROM devices WHERE status = 'pending' ORDER BY created_at ASC"
    )


def verify_all_pending():
    """Verify all pending devices"""
    print("=" * 50)
    print("Smart Network Monitor - Device Verifier")
    print("=" * 50)

    devices = get_pending_devices()

    if not devices:
        print("\nNo pending devices to verify.")
        print("Add devices via the dashboard or run network discovery.")
        return

    print(f"\nFound {len(devices)} pending device(s) to verify.")

    verified = 0
    failed = 0

    for device in devices:
        if verify_device(device):
            verified += 1
        else:
            failed += 1

    print("\n" + "=" * 50)
    print(f"Verification complete: {verified} verified, {failed} failed")
    print("=" * 50)


def verify_device_by_id(device_id):
    """Verify a specific device by ID"""
    result = execute_query("SELECT * FROM devices WHERE id = %s", (device_id,))
    if not result:
        print(f"Device ID {device_id} not found")
        return False
    return verify_device(result[0])


def main():
    """Main entry point"""
    if len(sys.argv) > 1:
        if sys.argv[1] == '--id' and len(sys.argv) > 2:
            device_id = int(sys.argv[2])
            verify_device_by_id(device_id)
        elif sys.argv[1] == '--loop':
            # Continuous verification mode
            interval = 300  # 5 minutes default
            if len(sys.argv) > 2:
                try:
                    interval = int(sys.argv[2])
                except ValueError:
                    print(f"Invalid interval, using {interval} seconds")

            print("=" * 70)
            print("  Device Verifier - Continuous Mode")
            print(f"  Verifying devices every {interval} seconds")
            print("  Press Ctrl+C to stop")
            print("=" * 70)
            print()

            cycle = 0
            try:
                while True:
                    cycle += 1
                    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                    print(f"\n[Cycle {cycle}] {timestamp}")
                    print("-" * 70)
                    verify_all_pending()
                    print(f"  Next verification in {interval} seconds...")
                    print("-" * 70)
                    time.sleep(interval)
            except KeyboardInterrupt:
                print("\n\n  Verification loop stopped by user.")
                print("=" * 70)
        elif sys.argv[1] == '--help':
            print("Usage:")
            print("  python device_verifier.py              # Verify all pending devices")
            print("  python device_verifier.py --id N       # Verify specific device by ID")
            print("  python device_verifier.py --loop       # Continuous mode (300s)")
            print("  python device_verifier.py --loop 60    # Continuous mode (60s)")
        else:
            print(f"Unknown argument: {sys.argv[1]}")
    else:
        verify_all_pending()


if __name__ == "__main__":
    main()
