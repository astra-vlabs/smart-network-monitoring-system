"""SNMP Poller - Collects metrics from verified/online network devices via SNMP"""

import os
import sys
import time
import schedule
from datetime import datetime, timedelta
from dotenv import load_dotenv

# Add parent directory to path for imports
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from db.database import execute_query

load_dotenv(os.path.join(os.path.dirname(__file__), '..', '.env'))

# SNMP OIDs (standard MIB-2 OIDs)
OIDS = {
    'sysUpTime': '1.3.6.1.2.1.1.3.0',
    'sysDescr': '1.3.6.1.2.1.1.1.0',
    # CPU - HOST-RESOURCES-MIB
    'hrProcessorLoad': '1.3.6.1.2.1.25.3.3.1.2',
    # Interface counters - IF-MIB
    'ifInOctets': '1.3.6.1.2.1.2.2.1.10',
    'ifOutOctets': '1.3.6.1.2.1.2.2.1.16',
    'ifInErrors': '1.3.6.1.2.1.2.2.1.14',
    'ifOutErrors': '1.3.6.1.2.1.2.2.1.20',
    'ifInDiscards': '1.3.6.1.2.1.2.2.1.13',
    'ifOutDiscards': '1.3.6.1.2.1.2.2.1.19',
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
    from pysnmp.hlapi.v1arch import get_cmd as getCmd, next_cmd as nextCmd
    SNMP_AVAILABLE = True
    PYSNMP_V7 = True
except ImportError:
    try:
        # pysnmp 4.x/5.x - older API
        from pysnmp.hlapi import (
            SnmpEngine, CommunityData, UdpTransportTarget, ContextData,
            ObjectType, ObjectIdentity, getCmd, nextCmd
        )
        SNMP_AVAILABLE = True
    except ImportError:
        print("Warning: pysnmp not installed. SNMP polling will not work.")

POLL_INTERVAL = int(os.getenv('SNMP_POLL_INTERVAL', 60))
SNMP_TIMEOUT = int(os.getenv('SNMP_TIMEOUT', 5))
OFFLINE_THRESHOLD_MINUTES = 5  # Mark offline if no response for this long


def snmp_get(ip, community, oid, port=161):
    """Perform SNMP GET operation"""
    if not SNMP_AVAILABLE:
        return None

    try:
        if PYSNMP_V7:
            # pysnmp 7.x API
            snmpDispatcher = SnmpDispatcher()
            try:
                iterator = getCmd(
                    snmpDispatcher,
                    CommunityData(community, mpModel=1),  # v2c
                    UdpTransportTarget((ip, port), timeout=SNMP_TIMEOUT, retries=2),
                    ObjectType(ObjectIdentity(oid))
                )
                errorIndication, errorStatus, _, varBinds = next(iterator)
            finally:
                snmpDispatcher.transport_dispatcher.close_dispatcher()
        else:
            # pysnmp 4.x/5.x API
            iterator = getCmd(
                SnmpEngine(),
                CommunityData(community, mpModel=1),  # v2c
                UdpTransportTarget((ip, port), timeout=SNMP_TIMEOUT, retries=2),
                ContextData(),
                ObjectType(ObjectIdentity(oid))
            )
            errorIndication, errorStatus, _, varBinds = next(iterator)

        if errorIndication or errorStatus:
            return None

        for varBind in varBinds:
            return varBind[1]
    except Exception:
        return None


def snmp_walk(ip, community, oid, port=161):
    """Perform SNMP WALK operation"""
    if not SNMP_AVAILABLE:
        return []

    results = []
    try:
        if PYSNMP_V7:
            # pysnmp 7.x API
            snmpDispatcher = SnmpDispatcher()
            try:
                for (errorIndication, errorStatus, _, varBinds) in nextCmd(
                    snmpDispatcher,
                    CommunityData(community, mpModel=1),
                    UdpTransportTarget((ip, port), timeout=SNMP_TIMEOUT, retries=2),
                    ObjectType(ObjectIdentity(oid)),
                    lexicographicMode=False
                ):
                    if errorIndication or errorStatus:
                        break
                    for varBind in varBinds:
                        results.append((str(varBind[0]), varBind[1]))
            finally:
                snmpDispatcher.transport_dispatcher.close_dispatcher()
        else:
            # pysnmp 4.x/5.x API
            for (errorIndication, errorStatus, _, varBinds) in nextCmd(
                SnmpEngine(),
                CommunityData(community, mpModel=1),
                UdpTransportTarget((ip, port), timeout=SNMP_TIMEOUT, retries=2),
                ContextData(),
                ObjectType(ObjectIdentity(oid)),
                lexicographicMode=False
            ):
                if errorIndication or errorStatus:
                    break
                for varBind in varBinds:
                    results.append((str(varBind[0]), varBind[1]))
    except Exception:
        pass

    return results


def get_active_devices():
    """Get devices that should be polled (verified or online, not disabled/pending)"""
    return execute_query(
        "SELECT * FROM devices WHERE status IN ('verified', 'online') ORDER BY name"
    )


def update_device_status(device_id, status, last_seen=None, error=None):
    """Update device status"""
    if last_seen:
        execute_query(
            "UPDATE devices SET status = %s, last_seen = %s, last_error = %s WHERE id = %s",
            (status, last_seen, error, device_id),
            fetch=False
        )
    else:
        execute_query(
            "UPDATE devices SET status = %s, last_error = %s WHERE id = %s",
            (status, error, device_id),
            fetch=False
        )


def insert_snmp_metric(device_id, ts, cpu, ram, ram_total, ram_used,
                       in_octets, out_octets, in_errors, out_errors,
                       in_discards, out_discards, uptime):
    """Insert SNMP metric"""
    query = """
        INSERT INTO snmp_metrics
        (device_id, ts, cpu_usage, ram_usage, ram_total, ram_used,
         in_octets, out_octets, in_errors, out_errors, in_discards, out_discards, uptime)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
    """
    return execute_query(query, (device_id, ts, cpu, ram, ram_total, ram_used,
                                  in_octets, out_octets, in_errors, out_errors,
                                  in_discards, out_discards, uptime), fetch=False)


def poll_device(device):
    """Poll a single device for SNMP metrics"""
    ip = device['ip_address']
    community = device.get('snmp_community', 'public')
    port = device.get('snmp_port', 161)
    device_id = device['id']
    device_name = device.get('name') or device.get('sys_name') or ip

    print(f"Polling: {device_name} ({ip})")

    now = datetime.utcnow()

    if not SNMP_AVAILABLE:
        print(f"  SNMP not available, skipping")
        return

    try:
        # Get uptime to verify device is reachable
        uptime_raw = snmp_get(ip, community, OIDS['sysUpTime'], port)

        if uptime_raw is None:
            print(f"  No response, checking offline threshold...")

            # Check if device should be marked offline
            if device.get('last_seen'):
                last_seen = device['last_seen']
                if isinstance(last_seen, str):
                    last_seen = datetime.strptime(last_seen, '%Y-%m-%d %H:%M:%S')
                threshold = datetime.utcnow() - timedelta(minutes=OFFLINE_THRESHOLD_MINUTES)
                if last_seen < threshold:
                    update_device_status(device_id, 'offline', error='SNMP timeout')
                    print(f"  Marked OFFLINE (no response for {OFFLINE_THRESHOLD_MINUTES}+ minutes)")
            return

        uptime = int(uptime_raw) // 100  # Convert from centiseconds

        # Get CPU (walk processor table and average)
        cpu_values = snmp_walk(ip, community, OIDS['hrProcessorLoad'], port)
        cpu = sum(int(v[1]) for v in cpu_values) / len(cpu_values) if cpu_values else None

        # Get interface counters (sum all interfaces)
        in_octets = sum(int(v[1]) for v in snmp_walk(ip, community, OIDS['ifInOctets'], port))
        out_octets = sum(int(v[1]) for v in snmp_walk(ip, community, OIDS['ifOutOctets'], port))
        in_errors = sum(int(v[1]) for v in snmp_walk(ip, community, OIDS['ifInErrors'], port))
        out_errors = sum(int(v[1]) for v in snmp_walk(ip, community, OIDS['ifOutErrors'], port))
        in_discards = sum(int(v[1]) for v in snmp_walk(ip, community, OIDS['ifInDiscards'], port))
        out_discards = sum(int(v[1]) for v in snmp_walk(ip, community, OIDS['ifOutDiscards'], port))

        # Insert metrics
        insert_snmp_metric(
            device_id=device_id,
            ts=now,
            cpu=cpu,
            ram=None,
            ram_total=None,
            ram_used=None,
            in_octets=in_octets,
            out_octets=out_octets,
            in_errors=in_errors,
            out_errors=out_errors,
            in_discards=in_discards,
            out_discards=out_discards,
            uptime=uptime
        )

        # Update device status to online
        update_device_status(device_id, 'online', now, error=None)

        cpu_str = f"CPU={cpu:.1f}% " if cpu else ""
        print(f"  OK: {cpu_str}In={in_octets}, Out={out_octets}")

    except Exception as e:
        print(f"  Error: {e}")
        update_device_status(device_id, device['status'], error=str(e))


def poll_all_devices():
    """Poll all active devices"""
    print(f"\n[{datetime.utcnow()}] Starting SNMP poll cycle...")

    devices = get_active_devices()

    if not devices:
        print("No verified/online devices to poll.")
        print("Add devices via the dashboard and run device_verifier.py to verify them.")
        return

    for device in devices:
        try:
            poll_device(device)
        except Exception as e:
            print(f"Error polling {device.get('name', device['ip_address'])}: {e}")

    print(f"Poll cycle complete. Polled {len(devices)} device(s).\n")


def main():
    """Main entry point"""
    print("=" * 50)
    print("Smart Network Monitor - SNMP Poller")
    print("=" * 50)
    print(f"Poll interval: {POLL_INTERVAL} seconds")
    print(f"SNMP available: {SNMP_AVAILABLE}")
    print(f"Offline threshold: {OFFLINE_THRESHOLD_MINUTES} minutes")
    print()

    # Initial poll
    poll_all_devices()

    # Schedule regular polling
    schedule.every(POLL_INTERVAL).seconds.do(poll_all_devices)

    print(f"Scheduler started. Polling every {POLL_INTERVAL} seconds...")
    print("Press Ctrl+C to stop.\n")

    try:
        while True:
            schedule.run_pending()
            time.sleep(1)
    except KeyboardInterrupt:
        print("\nStopping SNMP poller...")


if __name__ == "__main__":
    main()
