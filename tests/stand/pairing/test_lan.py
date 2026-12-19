"""Finding the home network: the default route's interface, its subnet, and the router's MAC,
and whether the router is an Android phone's hotspot."""

import dataclasses
import ipaddress
import sys

from lemonaid.stand.pairing import lan, store

_SERVICE = "5A1E7C0D-0000-4000-8000-000000000001"
_GLOBAL = f"""<dictionary> {{
  PrimaryInterface : en7
  PrimaryService : {_SERVICE}
  Router : 10.20.30.1
}}
"""
_RESOLVED = """<dictionary> {
  ARPResolvedHardwareAddress : 2:0:5e:a:b:c
  ARPResolvedIPAddress : 10.20.30.1
  Addresses : <array> {
    0 : 10.20.30.40
  }
  InterfaceName : en7
  Router : 10.20.30.1
  SubnetMasks : <array> {
    0 : 255.255.255.0
  }
}
"""
_UNRESOLVED = "\n".join(line for line in _RESOLVED.splitlines() if "ARPResolved" not in line)


# What `ipconfig getpacket` shows for a lease from an Android phone's hotspot, cut short.
_ANDROID_PACKET = """op = BOOTREPLY
yiaddr = 10.20.30.40
options:
Options count is 3
dhcp_message_type (uint8): ACK 0x5
router (ip_mult): {10.20.30.1}
vendor_specific (opaque):\x20
0000  41 4e 44 52 4f 49 44 5f  4d 45 54 45 52 45 44     ANDROID_METERED

end (none):
"""


def _scutil(service_ipv4, packet=""):
    def run(*command, given=""):
        shown = {
            "show State:/Network/Global/IPv4\n": _GLOBAL,
            f"show State:/Network/Service/{_SERVICE}/IPv4\n": service_ipv4,
        }
        if command == ("ipconfig", "getpacket", "en7"):
            return packet
        return shown.get(given, "") if command == ("scutil",) else ""

    return run


_LINUX = {
    ("ip", "-4", "route", "show", "default"): "default via 10.20.30.1 dev wlan0 proto dhcp\n",
    ("ip", "-4", "-o", "addr", "show", "dev", "wlan0"): "3: wlan0    inet 10.20.30.40/24 brd"
    " 10.20.30.255 scope global wlan0\\       valid_lft forever\n",
    ("ip", "neigh", "show", "10.20.30.1"): "10.20.30.1 dev wlan0 lladdr 02:00:5e:0a:0b:0c STALE\n",
}
_WANTED = lan.Spot(
    "10.20.30.40", ipaddress.IPv4Network("10.20.30.0/24"), "02:00:5e:0a:0b:0c", "10.20.30.1", False
)


def test_macos_names_the_address_subnet_and_router(monkeypatch):
    monkeypatch.setattr(sys, "platform", "darwin")
    monkeypatch.setattr(lan, "_run", _scutil(_RESOLVED))

    assert lan.here() == _WANTED


def test_macos_knows_an_android_phones_hotspot_by_its_dhcp_vendor_option(monkeypatch):
    monkeypatch.setattr(sys, "platform", "darwin")
    monkeypatch.setattr(lan, "_run", _scutil(_RESOLVED, _ANDROID_PACKET))

    assert lan.here() == dataclasses.replace(_WANTED, hotspot=True)


def test_another_vendor_option_is_not_a_hotspot():
    packet = _ANDROID_PACKET.replace("4d 45 54 45 52 45 44", "4d 45 54 45 52 45 45")

    assert lan.vendor_option(packet) == b"ANDROID_METEREE"
    assert lan.vendor_option("op = BOOTREPLY\n") == b""


def test_macos_before_it_has_resolved_the_router_is_nowhere_yet(monkeypatch):
    monkeypatch.setattr(sys, "platform", "darwin")
    monkeypatch.setattr(lan, "_run", _scutil(_UNRESOLVED))

    assert lan.here() is None


def test_linux_names_the_address_subnet_and_router(monkeypatch):
    monkeypatch.setattr(sys, "platform", "linux")
    monkeypatch.setattr(lan, "_run", lambda *command, given="": _LINUX.get(command, ""))

    assert lan.here() == _WANTED


def test_a_router_not_yet_looked_up_is_asked_and_named_next_time(monkeypatch):
    nudged = []
    monkeypatch.setattr(sys, "platform", "linux")
    found = {**_LINUX, ("ip", "neigh", "show", "10.20.30.1"): "10.20.30.1 dev wlan0 FAILED\n"}
    monkeypatch.setattr(lan, "_run", lambda *command, given="": found.get(command, ""))
    monkeypatch.setattr(lan, "_nudge", nudged.append)

    assert lan.here() is None
    assert nudged == ["10.20.30.1"]


def test_no_default_route_is_nowhere(monkeypatch):
    monkeypatch.setattr(sys, "platform", "darwin")
    monkeypatch.setattr(lan, "_run", lambda *command, given="": "")

    assert lan.here() is None


def test_home_is_every_router_recorded_unless_one_replaces_them():
    assert lan.home() == frozenset()

    lan.record_home("02:00:5e:0a:0b:0c", keep_others=True)
    lan.record_home("02:00:5e:0d:0e:0f", keep_others=True)
    assert lan.home() == {"02:00:5e:0a:0b:0c", "02:00:5e:0d:0e:0f"}

    lan.record_home("02:00:5e:ff:ff:ff", keep_others=False)
    assert lan.home() == {"02:00:5e:ff:ff:ff"}


def test_the_single_router_of_earlier_versions_is_still_home():
    with store.changing("home.json") as found:
        found["router"] = "02:00:5e:0a:0b:0c"
    assert lan.home() == {"02:00:5e:0a:0b:0c"}

    lan.record_home("02:00:5e:0d:0e:0f", keep_others=True)
    assert lan.home() == {"02:00:5e:0a:0b:0c", "02:00:5e:0d:0e:0f"}
    assert "router" not in store.read("home.json")
