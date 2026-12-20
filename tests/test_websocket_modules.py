"""WebSocket commands ``bakalari/get_<module>`` for the modules added in 1.10."""

from __future__ import annotations

from homeassistant.core import HomeAssistant
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry
from pytest_homeassistant_custom_component.typing import WebSocketGenerator

from tests import fakes
from tests.conftest import CHILD_KEY


async def _setup(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()


@pytest.mark.usefixtures("enable_custom_integrations", "fake_api")
async def test_get_user_returns_the_profile(
    hass: HomeAssistant, entry: MockConfigEntry, hass_ws_client: WebSocketGenerator
) -> None:
    """``bakalari/get_user`` answers ``{"user": UserInfo}`` of the child."""
    await _setup(hass, entry)
    client = await hass_ws_client(hass)

    await client.send_json_auto_id(
        {"type": "bakalari/get_user", "config_entry_id": entry.entry_id}
    )
    msg = await client.receive_json()
    assert msg["success"], msg
    user = msg["result"]["user"]
    assert user["full_name"] == "Svoboda Matyáš, 6.B"
    assert user["school_class"] == {"id": "1W", "abbrev": "6.B", "name": ""}
    assert user["school_organization_name"] == "Testovací škola"
    assert user["modules"]["Marks"] == ["ShowMarks"]
    assert {"module": "Marks", "rights": ["ShowMarks"]} in user["enabled_modules"]

    # An explicit child key works too; an unknown one yields an empty profile.
    await client.send_json_auto_id(
        {
            "type": "bakalari/get_user",
            "config_entry_id": entry.entry_id,
            "child_key": CHILD_KEY,
        }
    )
    msg = await client.receive_json()
    assert msg["success"]
    assert msg["result"]["user"]["full_name"] == "Svoboda Matyáš, 6.B"

    await client.send_json_auto_id(
        {
            "type": "bakalari/get_user",
            "config_entry_id": entry.entry_id,
            "child_key": "https://other|1",
        }
    )
    msg = await client.receive_json()
    assert msg["success"]
    assert msg["result"]["user"] == {}


@pytest.mark.usefixtures("enable_custom_integrations", "fake_api")
async def test_get_events_returns_the_snapshot(
    hass: HomeAssistant, entry: MockConfigEntry, hass_ws_client: WebSocketGenerator
) -> None:
    """``bakalari/get_events`` answers ``{"events": [...]}``."""
    await _setup(hass, entry)
    client = await hass_ws_client(hass)

    await client.send_json_auto_id(
        {"type": "bakalari/get_events", "config_entry_id": entry.entry_id}
    )
    msg = await client.receive_json()
    assert msg["success"], msg
    assert msg["result"] == {"events": []}


@pytest.mark.usefixtures("enable_custom_integrations", "fake_api")
async def test_get_payments_without_the_module(
    hass: HomeAssistant, entry: MockConfigEntry, hass_ws_client: WebSocketGenerator
) -> None:
    """A school without Payments gets ``module_unavailable``."""
    await _setup(hass, entry)
    client = await hass_ws_client(hass)

    await client.send_json_auto_id(
        {"type": "bakalari/get_payments", "config_entry_id": entry.entry_id}
    )
    msg = await client.receive_json()
    assert not msg["success"]
    assert msg["error"] == {
        "code": "module_unavailable",
        "message": "Modul 'payments' není dostupný.",
    }


@pytest.mark.usefixtures("enable_custom_integrations", "fake_api")
async def test_get_payments_returns_the_class_fund(
    hass: HomeAssistant, entry: MockConfigEntry, hass_ws_client: WebSocketGenerator
) -> None:
    """``bakalari/get_payments`` answers the raw class fund snapshot."""
    fakes.PAYLOADS["user"] = fakes.user_payload({"Module": "Payments", "Rights": []})
    fakes.PAYLOADS["payments_summary"] = {
        "StudentNameWithClass": "Novák Jan (1.A)",
        "Balance": 1000.00,
        "Spent": -5052.97,
    }
    fakes.PAYLOADS["payments_classfund"] = fakes.CLASSFUND_PAYLOAD
    fakes.PAYLOADS["payments_info"] = fakes.PAYMENT_INFO_PAYLOAD
    await _setup(hass, entry)
    client = await hass_ws_client(hass)

    await client.send_json_auto_id(
        {"type": "bakalari/get_payments", "config_entry_id": entry.entry_id}
    )
    msg = await client.receive_json()
    assert msg["success"], msg
    payments = msg["result"]["payments"]
    assert payments["summary"] == {
        "student_name_with_class": "Novák Jan (1.A)",
        "balance": 1000.0,
        "spent": -5052.97,
    }
    fund = payments["fund"]
    assert fund["total_income"] == 550.0
    assert fund["total_expense"] == -440.0
    assert [m["label"] for m in fund["months"]] == ["2024-09", "2024-08"]
    assert fund["months"][0] == {
        "date": "2024-09-01",
        "label": "2024-09",
        "monthly_balance": 160.0,
        "items": [
            {
                "description": "Kino 1.A",
                "amount": -40.0,
                "date": "2024-09-04",
                "is_income": False,
                "is_expense": True,
            },
            {
                "description": "Příjem z banky (Jana Nováková)",
                "amount": 200.0,
                "date": "2024-09-02",
                "is_income": True,
                "is_expense": False,
            },
        ],
    }
    assert payments["payment_info"] == {
        "instructions": "Pro platbu do třídního fondu použijte níže uvedený bankovní účet.",
        "bank_account": "76327632/0300",
        "variable_symbol": "123456789",
        "specific_symbol": "1111",
        "amount": 0.0,
        "message": "1.A  Novák Jan třídní fond",
    }
