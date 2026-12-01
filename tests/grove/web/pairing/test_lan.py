"""Finding the home network: the default route's interface, its subnet, and the router's MAC."""

import ipaddress
import sys

from lemonaid.grove.web.pairing import lan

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


def _scutil(service_ipv4):
    def run(*command, given=""):
        shown = {
            "show State:/Network/Global/IPv4\n": _GLOBAL,
            f"show State:/Network/Service/{_SERVICE}/IPv4\n": service_ipv4,
        }
        return shown.get(given, "") if command == ("scutil",) else ""

    return run


_LINUX = {
    ("ip", "-4", "route", "show", "default"): "default via 10.20.30.1 dev wlan0 proto dhcp\n",
    ("ip", "-4", "-o", "addr", "show", "dev", "wlan0"): "3: wlan0    inet 10.20.30.40/24 brd"
    " 10.20.30.255 scope global wlan0\\       valid_lft forever\n",
    ("ip", "neigh", "show", "10.20.30.1"): "10.20.30.1 dev wlan0 lladdr 02:00:5e:0a:0b:0c STALE\n",
}
_WANTED = lan.Spot("10.20.30.40", ipaddress.IPv4Network("10.20.30.0/24"), "02:00:5e:0a:0b:0c")


def test_macos_names_the_address_subnet_and_router(monkeypatch):
    monkeypatch.setattr(sys, "platform", "darwin")
    monkeypatch.setattr(lan, "_run", _scutil(_RESOLVED))

    assert lan.here() == _WANTED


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


def test_home_is_the_router_recorded():
    assert lan.home() == ""

    lan.record_home("02:00:5e:0a:0b:0c")

    assert lan.home() == "02:00:5e:0a:0b:0c"
