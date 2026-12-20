"""What-if predictor: argument parsing, coordinator errors, service and WebSocket."""

from __future__ import annotations

import asyncio
from typing import Any

from async_bakalari_api import PredictedMark
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import frame as ha_frame
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry
from pytest_homeassistant_custom_component.typing import WebSocketGenerator

from custom_components.bakalari import _parse_predicted_marks
from custom_components.bakalari.children import ChildrenIndex
from custom_components.bakalari.const import CONF_CHILDREN, DOMAIN
from custom_components.bakalari.coordinator_marks import BakalariMarksCoordinator
from tests import fakes
from tests.conftest import CHILD_KEY

from .test_coordinator import FakeConfigEntry, FakeHass, _make_child_options

# ------------------------------------------------------- _parse_predicted_marks


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ([{"mark": "1", "weight": 5}], [("1", 5)]),
        ([{"mark": "2-", "weight": "3"}], [("2-", 3)]),
        ([{"mark_text": "1"}], [("1", 1)]),
        (["1:5", "2"], [("1", 5), ("2", 1)]),
        ([" 1 : 2 "], [("1", 2)]),
        ([{"mark": "1", "weight": 5}, "2:1"], [("1", 5), ("2", 1)]),
        ([3], [("3", 1)]),
    ],
)
def test_parse_predicted_marks_accepts_dicts_and_strings(
    raw: Any, expected: list[tuple[str, int]]
) -> None:
    """Dicts with mark/weight and ``mark:weight`` strings normalise to pairs."""
    assert _parse_predicted_marks(raw) == expected


@pytest.mark.parametrize(
    ("raw", "message"),
    [
        (None, "alespoň jednu známku"),
        ([], "alespoň jednu známku"),
        ("1:5", "alespoň jednu známku"),
        ([{"mark": "1", "weight": "x"}], "Neplatná váha"),
        (["1:x"], "Neplatná váha"),
        ([{"mark": "1", "weight": 0}], "Neplatná známka"),
        ([{"weight": 2}], "Neplatná známka"),
        ([":3"], "Neplatná známka"),
    ],
)
def test_parse_predicted_marks_rejects_bad_input(raw: Any, message: str) -> None:
    """Missing marks, bad weights and empty mark texts raise a Czech error."""
    with pytest.raises(HomeAssistantError, match=message):
        _parse_predicted_marks(raw)


# ---------------------------------------------- BakalariMarksCoordinator.what_if


class FakeWhatIfClient:
    """Fake BakalariClient whose ``async_what_if`` returns a scripted result."""

    def __init__(self, result: dict[str, Any] | None) -> None:
        """Store the result to return."""
        self.result = result
        self.calls: list[tuple[str, list[tuple[str, int]]]] = []

    async def async_what_if(
        self, subject_id: str, marks: list[tuple[str, int]]
    ) -> dict[str, Any] | None:
        """Record the call and return the result."""
        self.calls.append((subject_id, marks))
        return self.result


def _make_marks_coordinator(
    monkeypatch: pytest.MonkeyPatch, result: dict[str, Any] | None
) -> tuple[BakalariMarksCoordinator, FakeWhatIfClient, str]:
    loop = asyncio.get_event_loop()
    hass = FakeHass(loop)
    ha_frame._hass.hass = hass  # pyright: ignore[]
    monkeypatch.setattr(ha_frame, "report_usage", lambda *a, **k: None)
    entry = FakeConfigEntry(
        entry_id="entry-whatif",
        options={CONF_CHILDREN: {"c1": _make_child_options("srv", "u1")}},
    )
    children = ChildrenIndex.from_entry(entry)
    child_key = children.children[0].key
    client = FakeWhatIfClient(result)
    coord = BakalariMarksCoordinator(hass, entry, children, {child_key: client})  # pyright: ignore[]
    return coord, client, child_key


async def test_what_if_passes_marks_to_the_client(monkeypatch: pytest.MonkeyPatch):
    """The coordinator resolves the child and forwards subject and marks."""
    coord, client, ck = _make_marks_coordinator(monkeypatch, {"average": 1.5})
    coord.data = {"subjects_by_child": {ck: {"28": {"id": "28"}}}}

    result = await coord.async_what_if(None, "28", [("1", 5)])

    assert result == {"average": 1.5}
    assert client.calls == [("28", [("1", 5)])]
    assert await coord.async_what_if(ck, "28", [("2", 1)]) == {"average": 1.5}


async def test_what_if_without_subjects_cache_skips_the_check(
    monkeypatch: pytest.MonkeyPatch,
):
    """Before the first marks fetch any subject id is sent to the server."""
    coord, client, _ck = _make_marks_coordinator(monkeypatch, {"average": 2.0})

    assert await coord.async_what_if(None, "99", [("1", 1)]) == {"average": 2.0}
    assert client.calls == [("99", [("1", 1)])]


async def test_what_if_unknown_child(monkeypatch: pytest.MonkeyPatch):
    """An unknown child key is refused before any request."""
    coord, client, _ck = _make_marks_coordinator(monkeypatch, {"average": 2.0})

    with pytest.raises(HomeAssistantError, match="Neznámé dítě: nope"):
        await coord.async_what_if("nope", "28", [("1", 1)])
    assert client.calls == []


async def test_what_if_unknown_subject(monkeypatch: pytest.MonkeyPatch):
    """A subject missing from the fetched subjects is refused."""
    coord, client, ck = _make_marks_coordinator(monkeypatch, {"average": 2.0})
    coord.data = {"subjects_by_child": {ck: {"28": {"id": "28"}}}}

    with pytest.raises(HomeAssistantError, match="Neznámý předmět '31'"):
        await coord.async_what_if(ck, "31", [("1", 1)])
    assert client.calls == []


async def test_what_if_matches_ids_with_surrounding_spaces(
    monkeypatch: pytest.MonkeyPatch,
):
    """Some schools pad subject ids (" 1" for Czech); the trimmed id must still match.

    The sensors publish trimmed ids, so cards and automations send "1" while
    the snapshot and the server know the subject as " 1".
    """
    coord, client, ck = _make_marks_coordinator(monkeypatch, {"average": 1.2})
    coord.data = {"subjects_by_child": {ck: {" 1": {"id": " 1"}, "28": {"id": "28"}}}}

    assert await coord.async_what_if(ck, "1", [("1", 1)]) == {"average": 1.2}
    assert await coord.async_what_if(ck, " 1", [("1", 1)]) == {"average": 1.2}
    # The server gets the id exactly as it reported it.
    assert client.calls == [(" 1", [("1", 1)]), (" 1", [("1", 1)])]


async def test_what_if_server_failure(monkeypatch: pytest.MonkeyPatch):
    """A client returning None (403, network) becomes a Czech error."""
    coord, _client, ck = _make_marks_coordinator(monkeypatch, None)

    with pytest.raises(HomeAssistantError, match="Předvídač se nepodařilo zavolat"):
        await coord.async_what_if(ck, "28", [("1", 1)])


# --------------------------------------------------------------- end to end


def _school_with_predictor() -> None:
    fakes.PAYLOADS["marks_subjects"] = fakes.SUBJECTS_PAYLOAD
    fakes.PAYLOADS["what_if"] = fakes.WHAT_IF_PAYLOAD


async def _setup(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()


def _assert_documented_result(result: dict[str, Any]) -> None:
    assert result["subject_id"] == "28"
    assert result["subject_abbr"] == "ČJL"
    assert result["subject_name"] == "Český jazyk a literatura"
    assert result["average_text"] == "2,59 "
    assert result["average"] == 2.59
    assert result["points_only"] is False
    assert result["prediction_enabled"] is True
    assert result["temporary_mark"] == ""
    assert result["subject_note"] == ""
    assert result["temporary_mark_note"] == ""
    assert [m["mark_text"] for m in result["marks"]] == ["3", "3-", "1"]
    assert [m["is_predicted"] for m in result["marks"]] == [False, False, True]
    assert result["marks"][0] == {
        "id": "BNMPSLI70(",
        "mark_text": "3",
        "weight": 5,
        "caption": "Májovci + R + L",
        "date": "2020-01-28T00:00:00+01:00",
        "is_points": False,
        "points_text": "",
        "max_points": 0,
        "is_predicted": False,
    }
    assert result["marks"][2]["id"] is None


@pytest.mark.usefixtures("enable_custom_integrations", "fake_api")
async def test_predict_average_service_returns_the_prediction(
    hass: HomeAssistant, entry: MockConfigEntry
) -> None:
    """The service forwards the marks and answers with the parsed result."""
    _school_with_predictor()
    await _setup(hass, entry)

    response = await hass.services.async_call(
        DOMAIN,
        "predict_average",
        {
            "child_key": CHILD_KEY,
            "subject_id": "28",
            "marks": [{"mark": "1", "weight": 3}, "2:1"],
        },
        blocking=True,
        return_response=True,
    )

    assert response is not None
    _assert_documented_result(dict(response))
    assert [
        ("28", [PredictedMark("1", weight=3), PredictedMark("2", weight=1)])
    ] == fakes.WHAT_IF_CALLS


@pytest.mark.usefixtures("enable_custom_integrations", "fake_api")
async def test_predict_average_service_errors(
    hass: HomeAssistant, entry: MockConfigEntry
) -> None:
    """Unknown subjects, bad marks and a refusing server raise HomeAssistantError."""
    _school_with_predictor()
    await _setup(hass, entry)

    with pytest.raises(HomeAssistantError, match="Neznámý předmět '99'"):
        await hass.services.async_call(
            DOMAIN,
            "predict_average",
            {"subject_id": "99", "marks": ["1"]},
            blocking=True,
            return_response=True,
        )
    with pytest.raises(HomeAssistantError, match="alespoň jednu známku"):
        await hass.services.async_call(
            DOMAIN,
            "predict_average",
            {"subject_id": "28", "marks": []},
            blocking=True,
            return_response=True,
        )
    assert fakes.WHAT_IF_CALLS == []

    fakes.PAYLOADS["what_if"] = None  # the school has the predictor disabled
    with pytest.raises(HomeAssistantError, match="Předvídač se nepodařilo zavolat"):
        await hass.services.async_call(
            DOMAIN,
            "predict_average",
            {"subject_id": "28", "marks": ["1:5"]},
            blocking=True,
            return_response=True,
        )
    assert len(fakes.WHAT_IF_CALLS) == 1


@pytest.mark.usefixtures("enable_custom_integrations", "fake_api")
async def test_what_if_websocket_command(
    hass: HomeAssistant, entry: MockConfigEntry, hass_ws_client: WebSocketGenerator
) -> None:
    """``bakalari/what_if`` answers ``{"result": ...}`` or ``what_if_failed``."""
    _school_with_predictor()
    await _setup(hass, entry)
    client = await hass_ws_client(hass)

    await client.send_json_auto_id(
        {
            "type": "bakalari/what_if",
            "config_entry_id": entry.entry_id,
            "child_key": CHILD_KEY,
            "subject_id": "28",
            "marks": [{"mark": "1", "weight": 3}],
        }
    )
    msg = await client.receive_json()
    assert msg["success"], msg
    _assert_documented_result(msg["result"]["result"])
    assert [("28", [PredictedMark("1", weight=3)])] == fakes.WHAT_IF_CALLS

    await client.send_json_auto_id(
        {
            "type": "bakalari/what_if",
            "config_entry_id": entry.entry_id,
            "subject_id": "99",
            "marks": ["1"],
        }
    )
    msg = await client.receive_json()
    assert not msg["success"]
    assert msg["error"]["code"] == "what_if_failed"
    assert msg["error"]["message"] == f"Neznámý předmět '99' pro dítě {CHILD_KEY}"

    await client.send_json_auto_id(
        {
            "type": "bakalari/what_if",
            "config_entry_id": entry.entry_id,
            "subject_id": "28",
            "marks": [{"mark": "1", "weight": 0}],
        }
    )
    msg = await client.receive_json()
    assert not msg["success"]
    assert msg["error"]["code"] == "what_if_failed"
    assert msg["error"]["message"].startswith("Neplatná známka")
