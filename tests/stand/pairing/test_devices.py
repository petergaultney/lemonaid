"""Paired devices: kept as hashes of their cookies, live for a week from their last use."""

from lemonaid.stand.pairing import devices, store

WEEK = devices.LASTS_SECONDS


def test_a_paired_cookie_finds_its_device_and_no_other_does():
    cookie = devices.pair("iPhone Safari", 1000.0)

    found, _ = devices.find(cookie, 1001.0)
    assert found is not None and found.label == "iPhone Safari"
    assert devices.find("not-a-cookie", 1001.0) == (None, False)
    assert cookie not in (store.folder() / "devices.json").read_text()


def test_a_device_lasts_a_week_from_its_last_use():
    cookie = devices.pair("phone", 0.0)

    found, touched = devices.find(cookie, WEEK - 1)
    assert found is not None and touched
    assert devices.find(cookie, 2 * WEEK - 2)[0] is not None
    assert devices.find(cookie, 4 * WEEK)[0] is None
    assert devices.listed(4 * WEEK) == []


def test_use_is_written_at_most_once_a_minute():
    cookie = devices.pair("phone", 0.0)

    assert devices.find(cookie, devices.TOUCH_SECONDS / 2)[1] is False
    assert devices.find(cookie, devices.TOUCH_SECONDS)[1] is True


def test_revoking_one_device_leaves_the_others():
    phone = devices.pair("phone", 0.0)
    laptop = devices.pair("laptop", 1.0)
    phone_id = devices.find(phone, 2.0)[0].id

    assert [d.label for d in devices.revoke({phone_id})] == ["phone"]
    assert devices.find(phone, 3.0)[0] is None
    assert devices.find(laptop, 3.0)[0] is not None


def test_revoking_all_unpairs_every_device():
    cookies = [devices.pair(label, 0.0) for label in ("phone", "laptop")]

    assert len(devices.revoke(None)) == 2
    assert all(devices.find(c, 1.0)[0] is None for c in cookies)
    assert devices.listed(1.0) == []


def test_a_devices_push_endpoints_stop_with_it():
    phone = devices.pair("phone", 0.0)
    laptop = devices.pair("laptop", 0.0)
    devices.link_push(devices.find(phone, 0.0)[0].id, "https://push.example/phone")
    devices.link_push(devices.find(laptop, 0.0)[0].id, "https://push.example/laptop")

    assert devices.pushable(1.0) == {"https://push.example/phone", "https://push.example/laptop"}

    devices.revoke({devices.find(phone, 1.0)[0].id})
    assert devices.pushable(1.0) == {"https://push.example/laptop"}
    assert devices.pushable(2 * WEEK) == set()


def test_a_device_paired_to_last_longer_does():
    cookie = devices.pair("laptop", 0.0, lasts=4 * WEEK)

    assert devices.find(cookie, 3 * WEEK)[0].expires == 7 * WEEK
    assert devices.find(cookie, 7 * WEEK - 1)[0] is not None


def test_a_view_only_device_is_kept_where_an_older_lemonaid_finds_no_device():
    cookie = devices.pair("maple", 0.0, view_only=True)

    assert devices._hash(cookie) not in store.read("devices.json")["devices"]
    for now in (1.0, devices.TOUCH_SECONDS, 2 * devices.TOUCH_SECONDS):
        found, _ = devices.find(cookie, now)
        assert found is not None and found.view_only
    assert [d.view_only for d in devices.listed(1.0)] == [True]
    devices.revoke({found.id})
    assert devices.find(cookie, now)[0] is None
