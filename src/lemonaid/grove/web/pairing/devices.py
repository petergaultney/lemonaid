"""Paired browsers. A browser keeps a random cookie and this file keeps its SHA-256 hash, so a
copy of the file pairs no one; 256 random bits need no salt. A device expires when it has gone
unused for as long as it was paired to last (`grove pair --lasts`)."""

import dataclasses
import hashlib
import secrets

from . import store

LASTS_SECONDS = 7 * 24 * 60 * 60  # unless `grove pair --lasts` says otherwise
TOUCH_SECONDS = 60.0  # a device's last use is written at most this often
_FILE = "devices.json"


@dataclasses.dataclass(frozen=True)
class Device:
    id: str
    label: str
    paired: float
    seen: float
    lasts: float  # seconds unused before it expires

    @property
    def expires(self) -> float:
        return self.seen + self.lasts


def _hash(cookie: str) -> str:
    return hashlib.sha256(cookie.encode()).hexdigest()


def _lasts(entry: dict) -> float:
    return float(entry.get("lasts", LASTS_SECONDS))


def _live(devices: dict, now: float) -> dict:
    return {h: d for h, d in devices.items() if now - d["seen"] < _lasts(d)}


def _device(entry: dict) -> Device:
    return Device(entry["id"], entry["label"], entry["paired"], entry["seen"], _lasts(entry))


def pair(label: str, now: float, lasts: float = LASTS_SECONDS) -> str:
    cookie = secrets.token_urlsafe(32)
    with store.changing(_FILE) as found:
        live = _live(found.get("devices", {}), now)
        taken = {d["id"] for d in live.values()}
        fresh = next(i for i in iter(lambda: secrets.token_hex(3), "") if i not in taken)
        live[_hash(cookie)] = {
            "id": fresh,
            "label": label,
            "paired": now,
            "seen": now,
            "lasts": lasts,
        }
        found["devices"] = live
    return cookie


def find(cookie: str, now: float) -> tuple[Device | None, bool]:
    """The device *cookie* pairs, if it is live, and whether its use was written just now, which
    starts its time again."""
    entry = _live(store.read(_FILE).get("devices", {}), now).get(_hash(cookie))
    if entry is None:
        return None, False

    if now - entry["seen"] < TOUCH_SECONDS:
        return _device(entry), False

    with store.changing(_FILE) as found:
        live = _live(found.get("devices", {}), now)
        entry = live.get(_hash(cookie))
        if entry is not None:
            entry["seen"] = now
        found["devices"] = live
    return (_device(entry), True) if entry else (None, False)


def listed(now: float) -> list[Device]:
    """The first paired first."""
    live = _live(store.read(_FILE).get("devices", {}), now)
    return sorted((_device(d) for d in live.values()), key=lambda d: d.paired)


def revoke(ids: set[str] | None) -> list[Device]:
    """*ids* None revokes every device."""
    with store.changing(_FILE) as found:
        devices = found.get("devices", {})
        gone = {h: d for h, d in devices.items() if ids is None or d["id"] in ids}
        found["devices"] = {h: d for h, d in devices.items() if h not in gone}
    return [_device(d) for d in gone.values()]


def link_push(device_id: str, endpoint: str) -> None:
    """Note that the paired device turned push notifications on at *endpoint*, so they stop when
    it is revoked or expires (`pushable`)."""
    with store.changing(_FILE) as found:
        for entry in found.get("devices", {}).values():
            if entry["id"] == device_id and endpoint not in entry.setdefault("push", []):
                entry["push"].append(endpoint)


def pushable(now: float) -> set[str]:
    """The push endpoints of live devices."""
    live = _live(store.read(_FILE).get("devices", {}), now)
    return {endpoint for d in live.values() for endpoint in d.get("push", [])}
