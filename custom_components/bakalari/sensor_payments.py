"""Class fund (třídní fond) sensor for Bakalari."""

from __future__ import annotations

from typing import Any

from homeassistant.components.sensor import SensorEntity, SensorStateClass

from .children import Child
from .coordinator_payments import BakalariPaymentsCoordinator, payment_items
from .entity import BakalariEntity

# Newest items exposed on the entity; the full history is in the WebSocket API.
ITEMS_LIMIT = 60


def payment_months(snapshot: dict[str, Any]) -> list[dict[str, Any]]:
    """Return the monthly summary of the fund in the server order (newest first).

    Each month: ``{"label", "date", "monthly_balance", "income", "expense", "count"}``
    where ``income`` is the sum of the positive and ``expense`` the sum of the
    negative amounts (a negative number or zero).
    """
    months: list[dict[str, Any]] = []
    for month in (snapshot.get("fund") or {}).get("months") or []:
        amounts = [
            float(item.get("amount") or 0.0) for item in month.get("items") or []
        ]
        months.append(
            {
                "label": month.get("label") or "",
                "date": month.get("date"),
                "monthly_balance": month.get("monthly_balance"),
                "income": sum(a for a in amounts if a > 0),
                "expense": sum(a for a in amounts if a < 0),
                "count": len(amounts),
            }
        )
    return months


def payment_info(snapshot: dict[str, Any]) -> dict[str, Any] | None:
    """Return the bank details for paying into the fund, ``None`` when unknown."""
    info = snapshot.get("payment_info")
    if not isinstance(info, dict):
        return None
    return {
        "bank_account": info.get("bank_account") or "",
        "variable_symbol": info.get("variable_symbol") or "",
        "specific_symbol": info.get("specific_symbol") or "",
        "amount": info.get("amount"),
        "message": info.get("message") or "",
        "instructions": info.get("instructions") or "",
    }


class BakalariPaymentsSensor(BakalariEntity, SensorEntity):
    """Class fund of a child: balance as the state, items and months as attributes."""

    _attr_icon = "mdi:piggy-bank"
    _attr_state_class = SensorStateClass.TOTAL
    _attr_native_unit_of_measurement = "Kč"
    _attr_suggested_display_precision = 0
    _unrecorded_attributes = frozenset({"items", "months"})

    def __init__(self, coordinator: BakalariPaymentsCoordinator, child: Child) -> None:
        """Initialize the sensor for a specific child."""
        super().__init__(coordinator, child)
        self.coordinator = coordinator
        self._attr_unique_id = f"{coordinator.entry.entry_id}:{child.key}:classfund"
        self._attr_name = f"Třídní fond - {child.short_name}"

    def _snapshot(self) -> dict[str, Any]:
        return self.coordinator.select_payments(self.child.key)

    @property
    def native_value(self) -> float | None:
        """Return the balance in CZK, None before the first successful fetch."""
        if not self.coordinator.has_snapshot(self.child.key):
            return None
        return (self._snapshot().get("summary") or {}).get("balance")

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Return the fund summary, items and payment details for cards and templates."""
        snap = self._snapshot()
        summary = snap.get("summary") or {}
        fund = snap.get("fund") or {}
        items = payment_items(snap)
        return {
            "child_key": self.child.key,
            "student": summary.get("student_name_with_class"),
            "balance": summary.get("balance"),
            "spent": summary.get("spent"),
            "total_income": fund.get("total_income"),
            "total_expense": fund.get("total_expense"),
            "items": items[:ITEMS_LIMIT],
            "months": payment_months(snap),
            "payment_info": payment_info(snap),
            "last_item": items[0] if items else None,
            "last_sync_ok": bool((self.coordinator.data or {}).get("last_sync_ok")),
        }
