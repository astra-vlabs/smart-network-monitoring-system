"""NetFlow Collector - Receives and stores NetFlow v5 data"""

import os
import sys
import struct
import socket
import threading
from datetime import datetime
from dotenv import load_dotenv

# Add parent directory to path for imports
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from db.database import insert_netflow_summary

load_dotenv(os.path.join(os.path.dirname(__file__), '..', '.env'))

NETFLOW_HOST = os.getenv('NETFLOW_HOST', '0.0.0.0')
NETFLOW_PORT = int(os.getenv('NETFLOW_PORT', 2055))

# NetFlow v5 header format (24 bytes)
NETFLOW_V5_HEADER = '>HHIIIIBBH'
NETFLOW_V5_HEADER_SIZE = 24

# NetFlow v5 record format (48 bytes per record)
NETFLOW_V5_RECORD = '>IIIHHIIIIHHBBBBHHBBH'
NETFLOW_V5_RECORD_SIZE = 48

# Protocol names
PROTOCOLS = {
    1: 'ICMP',
    6: 'TCP',
    17: 'UDP',
    47: 'GRE',
    50: 'ESP',
    89: 'OSPF',
}


def int_to_ip(ip_int):
    """Convert integer IP to dotted notation"""
    return socket.inet_ntoa(struct.pack('>I', ip_int))


def parse_netflow_v5(data):
    """Parse NetFlow v5 packet"""
    if len(data) < NETFLOW_V5_HEADER_SIZE:
        return None

    # Parse header
    header = struct.unpack(NETFLOW_V5_HEADER, data[:NETFLOW_V5_HEADER_SIZE])
    version = header[0]
    count = header[1]
    sys_uptime = header[2]
    unix_secs = header[3]
    unix_nsecs = header[4]
    flow_sequence = header[5]
    engine_type = header[6]
    engine_id = header[7]

    if version != 5:
        print(f"Unsupported NetFlow version: {version}")
        return None

    # Parse records
    records = []
    offset = NETFLOW_V5_HEADER_SIZE

    for i in range(count):
        if offset + NETFLOW_V5_RECORD_SIZE > len(data):
            break

        record_data = data[offset:offset + NETFLOW_V5_RECORD_SIZE]
        record = struct.unpack(NETFLOW_V5_RECORD, record_data)

        flow = {
            'src_ip': int_to_ip(record[0]),
            'dst_ip': int_to_ip(record[1]),
            'next_hop': int_to_ip(record[2]),
            'input_iface': record[3],
            'output_iface': record[4],
            'packets': record[5],
            'bytes': record[6],
            'first': record[7],
            'last': record[8],
            'src_port': record[9],
            'dst_port': record[10],
            'tcp_flags': record[12],
            'protocol': record[13],
            'tos': record[14],
            'src_as': record[15],
            'dst_as': record[16],
        }
        records.append(flow)
        offset += NETFLOW_V5_RECORD_SIZE

    return {
        'version': version,
        'count': count,
        'timestamp': datetime.utcfromtimestamp(unix_secs),
        'records': records
    }


def get_minute_bucket(dt):
    """Get the minute bucket for a timestamp"""
    return dt.replace(second=0, microsecond=0)


def handle_netflow_packet(data, source_ip):
    """Process and store NetFlow data"""
    parsed = parse_netflow_v5(data)

    if not parsed:
        return

    ts_bucket = get_minute_bucket(parsed['timestamp'])

    for flow in parsed['records']:
        try:
            insert_netflow_summary(
                ts_bucket=ts_bucket,
                src_ip=flow['src_ip'],
                dst_ip=flow['dst_ip'],
                src_port=flow['src_port'],
                dst_port=flow['dst_port'],
                protocol=flow['protocol'],
                bytes_count=flow['bytes'],
                packets=flow['packets']
            )

            proto_name = PROTOCOLS.get(flow['protocol'], str(flow['protocol']))
            print(f"[{ts_bucket}] {flow['src_ip']}:{flow['src_port']} -> "
                  f"{flow['dst_ip']}:{flow['dst_port']} ({proto_name}) "
                  f"{flow['bytes']} bytes, {flow['packets']} packets")

        except Exception as e:
            print(f"Error storing flow: {e}")


class NetFlowCollector:
    """UDP NetFlow collector"""

    def __init__(self, host, port):
        self.host = host
        self.port = port
        self.sock = None
        self.running = False

    def start(self):
        """Start the UDP collector"""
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
        print(f"NetFlow collector listening on {self.host}:{self.port} (UDP)")

        while self.running:
            try:
                self.sock.settimeout(1.0)
                data, addr = self.sock.recvfrom(65535)
                source_ip = addr[0]

                # Handle in thread
                thread = threading.Thread(
                    target=handle_netflow_packet,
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
        """Stop the collector"""
        self.running = False
        if self.sock:
            self.sock.close()


def main():
    """Main entry point"""
    print("=" * 50)
    print("Smart Network Monitor - NetFlow Collector")
    print("=" * 50)
    print(f"Listening on: {NETFLOW_HOST}:{NETFLOW_PORT}")
    print("Expecting NetFlow v5 packets")
    print()

    collector = NetFlowCollector(NETFLOW_HOST, NETFLOW_PORT)

    try:
        collector.start()
    except KeyboardInterrupt:
        print("\nStopping NetFlow collector...")
        collector.stop()


if __name__ == "__main__":
    main()
