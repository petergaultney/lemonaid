"""Where this machine is on its local network: the address of the interface that carries the
default route, that interface's subnet, and the router's MAC address, which tells the home network
from another that hands out the same subnet. The router's MAC needs no permission to read, where
the Wi-Fi network's name needs Location Services on macOS. macOS may keep its ARP table from
unprivileged processes, so there it comes from the system's own record of the network, through
`scutil`."""

import dataclasses
import ipaddress
import re
import socket
import subprocess
import sys

from . import store

_FILE = "home.json"
_MAC = re.compile(r"\b([0-9a-f]{1,2}(?::[0-9a-f]{1,2}){5})\b", re.IGNORECASE)


@dataclasses.dataclass(frozen=True)
class Spot:
    address: str
    network: ipaddress.IPv4Network
    router: str  # the default gateway's MAC address, as aa:bb:cc:dd:ee:ff


def _run(*command: str, given: str = "") -> str:
    try:
        cp = subprocess.run(
            command, input=given, capture_output=True, text=True, timeout=5, check=False
        )
    except (OSError, subprocess.TimeoutExpired):
        return ""

    return cp.stdout if cp.returncode == 0 else ""


def _entry(shown: str, key: str) -> str:
    """The value of *key* in a dictionary `scutil` shows, or of its first item if it is an array."""
    found = re.search(rf"^\s*{key} : (?:<array> \{{\s*0 : )?(\S+)", shown, re.MULTILINE)
    return found.group(1) if found else ""


def mac(text: str) -> str:
    """The MAC address in *text*, with each byte as two digits; macOS drops a leading zero."""
    found = _MAC.search(text)
    return ":".join(f"{int(b, 16):02x}" for b in found.group(1).split(":")) if found else ""


def macos_spot(global_ipv4: str, service_ipv4: str) -> Spot | None:
    """Where the machine is, from what `scutil` shows for `State:/Network/Global/IPv4` and for the
    primary service's IPv4 state, which names the router's MAC once the system has resolved it."""
    router = _entry(global_ipv4, "Router")
    address, mask = _entry(service_ipv4, "Addresses"), _entry(service_ipv4, "SubnetMasks")
    resolved = _entry(service_ipv4, "ARPResolvedIPAddress") == router
    hardware = mac(_entry(service_ipv4, "ARPResolvedHardwareAddress")) if resolved else ""
    if not (router and address and mask and hardware):
        return None

    interface = ipaddress.IPv4Interface(f"{address}/{mask}")
    return Spot(str(interface.ip), interface.network, hardware)


def linux_route(route: str) -> tuple[str, str]:
    """The gateway and interface in `ip -4 route show default`."""
    found = re.search(r"default via (\S+) dev (\S+)", route)
    return (found.group(1), found.group(2)) if found else ("", "")


def linux_interface(addr: str) -> ipaddress.IPv4Interface | None:
    """The first IPv4 address in `ip -4 -o addr show dev <interface>`."""
    found = re.search(r"\binet (\d+\.\d+\.\d+\.\d+/\d+)", addr)
    return ipaddress.IPv4Interface(found.group(1)) if found else None


def _nudge(gateway: str) -> None:
    """Send the router a datagram, so the system looks up its MAC address for next time."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as nudge:
            nudge.sendto(b"", (gateway, 9))  # the discard port
    except OSError:
        pass  # only a hint: the next look finds the MAC or doesn't


def _spot(gateway: str, interface: ipaddress.IPv4Interface | None, neighbor: str) -> Spot | None:
    router = mac(neighbor)
    if not (gateway and interface and router):
        if gateway and interface:
            _nudge(gateway)
        return None

    return Spot(str(interface.ip), interface.network, router)


def here() -> Spot | None:
    """Where this machine is now, or None when it has no default route or can't yet name the
    router."""
    if sys.platform == "darwin":
        global_ipv4 = _run("scutil", given="show State:/Network/Global/IPv4\n")
        service = _entry(global_ipv4, "PrimaryService")
        if not service:
            return None

        shown = _run("scutil", given=f"show State:/Network/Service/{service}/IPv4\n")
        return macos_spot(global_ipv4, shown)

    gateway, name = linux_route(_run("ip", "-4", "route", "show", "default"))
    if not (gateway and name):
        return None

    addr = _run("ip", "-4", "-o", "addr", "show", "dev", name)
    return _spot(gateway, linux_interface(addr), _run("ip", "neigh", "show", gateway))


def local_name() -> str:
    """This machine's multicast DNS name, such as `laptop.local`."""
    name = _run("scutil", "--get", "LocalHostName").strip() if sys.platform == "darwin" else ""
    return f"{name or socket.gethostname().split('.')[0]}.local"


def home() -> str:
    """The home router's MAC address, as `stand pair` recorded it, or ""."""
    return str(store.read(_FILE).get("router", ""))


def record_home(router: str) -> None:
    with store.changing(_FILE) as found:
        found["router"] = router
