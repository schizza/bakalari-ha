"""Class fund: coordinator diff and events, sensor attributes, end to end."""

from __future__ import annotations

import asyncio
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.helpers import frame as ha_frame
import pytest
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_capture_events,
)

from custom_components.bakalari.children import ChildrenIndex
from custom_components.bakalari.const import CONF_CHILDREN, DOMAIN
from custom_components.bakalari.coordinator_payments import (
    EVENT_NEW_PAYMENT,
    BakalariPaymentsCoordinator,
    payment_items,
)
from custom_components.bakalari.sensor_payments import payment_info, payment_months
from tests import fakes
from tests.conftest import CHILD_KEY

from .test_coordinator import FakeConfigEntry, FakeHass, _make_child_options


def _item(date: str | None, description: str, amount: float) -> dict[str, Any]:
    return {
        "description": description,
        "amount": amount,
        "date": date,
        "is_income": amount > 0,
        "is_expense": amount < 0,
    }


def _snapshot(*items: dict[str, Any], balance: float = 100.0) -> dict[str, Any]:
    """Build a client snapshot with every item in one month."""
    return {
        "summary": {
            "student_name_with_class": "Novák Jan (1.A)",
            "balance": balance,
            "spent": -50.0,
        },
        "fund": {
            "total_income": sum(i["amount"] for i in items if i["amount"] > 0),
            "total_expense": sum(i["amount"] for i in items if i["amount"] < 0),
            "months": [
                {
                    "date": "2024-09-01",
                    "label": "2024-09",
                    "monthly_balance": sum(i["amount"] for i in items),
                    "items": list(items),
                }
            ],
        },
        "payment_info": None,
    }


class FakePaymentsClient:
    """Fake BakalariClient returning a scripted sequence of snapshots."""

    def __init__(self, snapshots: list[dict[str, Any]]) -> None:
        """Store the snapshots to return, one per call; the last one repeats."""
        self.snapshots = list(snapshots)
        self.calls = 0

    async def async_get_classfund(self) -> dict[str, Any]:
        """Return the next snapshot."""
        self.calls += 1
        if len(self.snapshots) > 1:
            return self.snapshots.pop(0)
        return self.snapshots[0]


def _make_coordinator(
    monkeypatch: pytest.MonkeyPatch, snapshots: list[dict[str, Any]]
) -> tuple[BakalariPaymentsCoordinator, FakeHass, str]:
    loop = asyncio.get_event_loop()
    hass = FakeHass(loop)
    ha_frame._hass.hass = hass  # pyright: ignore[]
    monkeypatch.setattr(ha_frame, "report_usage", lambda *a, **k: None)
    entry = FakeConfigEntry(
        entry_id="entry-pay",
        options={CONF_CHILDREN: {"c1": _make_child_options("srv", "u1")}},
    )
    children = ChildrenIndex.from_entry(entry)
    child_key = children.children[0].key
    clients = {child_key: FakePaymentsClient(snapshots)}
    # Without a user coordinator the module gating is open.
    coord = BakalariPaymentsCoordinator(hass, entry, children, clients)  # pyright: ignore[]
    return coord, hass, child_key


# ---------------------------------------------------------------- helpers


def test_payment_items_are_flat_and_newest_first() -> None:
    """Items of every month are flattened, newest first, undated items last."""
    snap = {
        "fund": {
            "months": [
                {"items": [_item("2024-09-02", "b", 200), _item(None, "x", 1)]},
                {
                    "items": [
                        _item("2024-09-04", "a", -40),
                        _item("2024-08-01", "c", 350),
                    ]
                },
            ]
        }
    }
    items = payment_items(snap)
    assert [i["description"] for i in items] == ["a", "b", "c", "x"]
    assert items[0] == {
        "date": "2024-09-04",
        "description": "a",
        "amount": -40.0,
        "is_income": False,
    }
    assert items[1]["is_income"] is True
    assert payment_items({}) == []


def test_payment_months_and_info_shapes() -> None:
    """Monthly summary sums incomes and expenses; payment info is normalised."""
    snap = _snapshot(_item("2024-09-04", "a", -40), _item("2024-09-02", "b", 200))
    assert payment_months(snap) == [
        {
            "label": "2024-09",
            "date": "2024-09-01",
            "monthly_balance": 160,
            "income": 200.0,
            "expense": -40.0,
            "count": 2,
        }
    ]
    assert payment_info(snap) is None
    snap["payment_info"] = {
        "instructions": "",
        "bank_account": "76327632/0300",
        "variable_symbol": "123",
        "specific_symbol": "",
        "amount": 0.0,
        "message": "fond",
    }
    assert payment_info(snap) == {
        "bank_account": "76327632/0300",
        "variable_symbol": "123",
        "specific_symbol": "",
        "amount": 0.0,
        "message": "fond",
        "instructions": "",
    }


# ------------------------------------------------------------ coordinator


async def test_first_fetch_seeds_without_events(monkeypatch: pytest.MonkeyPatch):
    """The first fetch stores the snapshot and does not replay history as new."""
    snap = _snapshot(
        _item("2024-09-04", "Kino", -40), _item("2024-09-02", "Vklad", 200)
    )
    coord, hass, ck = _make_coordinator(monkeypatch, [snap])

    data = await coord._async_update_data()

    assert data["payments_by_child"][ck] is snap
    assert data["last_sync_ok"] is True
    assert hass.bus.events == []
    coord.data = data
    assert coord.select_payments(ck)["summary"]["balance"] == 100.0
    assert coord.select_payments(None) is snap
    assert coord.select_payments("unknown") == {}
    assert coord.has_snapshot(ck)


async def test_new_items_fire_one_event_each(monkeypatch: pytest.MonkeyPatch):
    """Items not seen before fire ``bakalari_new_payment`` oldest first."""
    first = _snapshot(_item("2024-09-02", "Vklad", 200))
    second = _snapshot(
        _item("2024-09-10", "Divadlo", -120),
        _item("2024-09-04", "Kino", -40),
        _item("2024-09-02", "Vklad", 200),
    )
    coord, hass, ck = _make_coordinator(monkeypatch, [first, second])

    coord.data = await coord._async_update_data()
    coord.data = await coord._async_update_data()

    assert [e[0] for e in hass.bus.events] == [EVENT_NEW_PAYMENT, EVENT_NEW_PAYMENT]
    kino, divadlo = (e[1] for e in hass.bus.events)
    assert kino == {
        "child_key": ck,
        "item": {
            "date": "2024-09-04",
            "description": "Kino",
            "amount": -40.0,
            "is_income": False,
        },
    }
    assert divadlo["item"]["description"] == "Divadlo"

    # Unchanged snapshot: nothing new.
    hass.bus.events.clear()
    coord.data = await coord._async_update_data()
    assert hass.bus.events == []


async def test_items_after_empty_start_are_new(monkeypatch: pytest.MonkeyPatch):
    """A fund that was empty at start reports its first item as new."""
    coord, hass, _ck = _make_coordinator(
        monkeypatch, [_snapshot(), _snapshot(_item("2024-09-02", "Vklad", 200))]
    )

    coord.data = await coord._async_update_data()
    assert hass.bus.events == []
    coord.data = await coord._async_update_data()

    assert len(hass.bus.events) == 1
    assert hass.bus.events[0][1]["item"]["description"] == "Vklad"


async def test_failed_fetch_keeps_previous_snapshot(monkeypatch: pytest.MonkeyPatch):
    """An empty client result keeps the last good snapshot and flags the sync."""
    good = _snapshot(_item("2024-09-02", "Vklad", 200))
    coord, hass, ck = _make_coordinator(monkeypatch, [good, {}])

    coord.data = await coord._async_update_data()
    coord.data = await coord._async_update_data()

    assert coord.data["payments_by_child"][ck] is good
    assert coord.data["last_sync_ok"] is False
    assert hass.bus.events == []


# -------------------------------------------------------------- end to end


def _school_with_payments() -> None:
    fakes.PAYLOADS["user"] = fakes.user_payload({"Module": "Payments", "Rights": []})
    fakes.PAYLOADS["payments_summary"] = {
        "StudentNameWithClass": "Novák Jan (1.A)",
        "Balance": 1000.00,
        "Spent": -5052.97,
    }
    fakes.PAYLOADS["payments_classfund"] = fakes.CLASSFUND_PAYLOAD


def _fund_state(hass: HomeAssistant):
    return next(
        s for s in hass.states.async_all("sensor") if "tridni_fond" in s.entity_id
    )


@pytest.mark.usefixtures("enable_custom_integrations", "fake_api")
async def test_sensor_exposes_balance_items_months_and_payment_info(
    hass: HomeAssistant, entry: MockConfigEntry
) -> None:
    """The sensor state is the balance in Kč with the documented attributes."""
    _school_with_payments()
    fakes.PAYLOADS["payments_info"] = fakes.PAYMENT_INFO_PAYLOAD
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    fund = _fund_state(hass)
    assert fund.state == "1000.0"
    attrs = fund.attributes
    assert attrs["unit_of_measurement"] == "Kč"
    assert attrs["state_class"] == "total"
    assert attrs["child_key"] == CHILD_KEY
    assert attrs["student"] == "Novák Jan (1.A)"
    assert attrs["balance"] == 1000.0
    assert attrs["spent"] == -5052.97
    assert attrs["total_income"] == 550.0
    assert attrs["total_expense"] == -440.0
    assert attrs["last_sync_ok"] is True

    assert [i["description"] for i in attrs["items"]] == [
        "Kino 1.A",
        "Příjem z banky (Jana Nováková)",
        "Pracovní sešit Chemie 1",
        "Příjem z banky (Jan Novák)",
    ]
    assert attrs["items"][0] == {
        "date": "2024-09-04",
        "description": "Kino 1.A",
        "amount": -40.0,
        "is_income": False,
    }
    assert attrs["last_item"] == attrs["items"][0]
    assert attrs["months"] == [
        {
            "label": "2024-09",
            "date": "2024-09-01",
            "monthly_balance": 160.0,
            "income": 200.0,
            "expense": -40.0,
            "count": 2,
        },
        {
            "label": "2024-08",
            "date": "2024-08-01",
            "monthly_balance": -50.0,
            "income": 350.0,
            "expense": -400.0,
            "count": 2,
        },
    ]
    assert attrs["payment_info"] == {
        "bank_account": "76327632/0300",
        "variable_symbol": "123456789",
        "specific_symbol": "1111",
        "amount": 0.0,
        "message": "1.A  Novák Jan třídní fond",
        "instructions": "Pro platbu do třídního fondu použijte níže uvedený bankovní účet.",
    }


@pytest.mark.usefixtures("enable_custom_integrations", "fake_api")
async def test_sensor_without_payment_info_and_new_payment_event(
    hass: HomeAssistant, entry: MockConfigEntry
) -> None:
    """Schools without payment details give None; a refresh fires new items."""
    _school_with_payments()
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    assert _fund_state(hass).attributes["payment_info"] is None
    assert len(_fund_state(hass).attributes["items"]) == 4

    events = async_capture_events(hass, EVENT_NEW_PAYMENT)
    fakes.PAYLOADS["payments_classfund"] = {
        "MonthlyData": [
            {
                "Date": "2024-10-01T00:00:00+02:00",
                "MonthlyBalance": -90,
                "Items": [
                    {
                        "Description": "Divadlo",
                        "Date": "2024-10-03T00:00:00+02:00",
                        "Amount": -90,
                    }
                ],
            },
            *fakes.CLASSFUND_PAYLOAD["MonthlyData"],
        ]
    }
    await hass.services.async_call(DOMAIN, "refresh_payments", {}, blocking=True)
    await hass.async_block_till_done()

    assert len(events) == 1
    assert events[0].data == {
        "child_key": CHILD_KEY,
        "item": {
            "date": "2024-10-03",
            "description": "Divadlo",
            "amount": -90.0,
            "is_income": False,
        },
    }
    fund = _fund_state(hass)
    assert fund.attributes["last_item"]["description"] == "Divadlo"
    assert len(fund.attributes["items"]) == 5
    assert fund.attributes["months"][0]["label"] == "2024-10"
