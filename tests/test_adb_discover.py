"""Unit tests for LAN ADB discovery (mDNS parsing, port list validation, TCP probing)."""

from __future__ import annotations

import socket
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from sniff_sniff.sensors.adb_discover import (
    parse_adb_mdns_services,
    parse_port_list,
    probe_tcp_port,
)


class TestAdbDiscovery(unittest.TestCase):
    def test_parse_adb_mdns_services(self) -> None:
        sample = """List of discovered mdns services
adb-137972553B005679-ab12cd\t_adb-tls-connect._tcp.\t192.168.100.76:38421
adb-137972553B005679-xy98zw\t_adb-tls-pairing._tcp.\t192.168.100.76:41222
adb-other-1234\t_adb-tls-connect._tcp\t192.168.100.91:40111
"""
        endpoints = parse_adb_mdns_services(sample)
        self.assertEqual(endpoints, ["192.168.100.76:38421", "192.168.100.91:40111"])

    def test_parse_port_list(self) -> None:
        self.assertEqual(parse_port_list("5555"), (5555,))
        self.assertEqual(parse_port_list("5555, 5556, 5555"), (5555, 5556))
        with self.assertRaises(ValueError):
            parse_port_list("")
        with self.assertRaises(ValueError):
            parse_port_list("70000")

    def test_probe_tcp_port_against_local_socket(self) -> None:
        srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        srv.bind(("127.0.0.1", 0))
        srv.listen(1)
        port = srv.getsockname()[1]
        try:
            self.assertTrue(probe_tcp_port("127.0.0.1", port, timeout_s=0.5))
        finally:
            srv.close()
        self.assertFalse(probe_tcp_port("127.0.0.1", port, timeout_s=0.2))


if __name__ == "__main__":
    unittest.main()
