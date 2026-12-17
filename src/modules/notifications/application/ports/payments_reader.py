"""Outbound ports: the recurring payments a reminder may mention.

The cadence of a subscription and the terms of a loan stay owned by their modules;
the hexagon only says what it needs to know about each."""

from typing import Protocol
from uuid import UUID

from src.modules.notifications.domain.due_payments import LoanTerms, SubscriptionSchedule


class SubscriptionScheduleReader(Protocol):
    async def schedules(
        self, user_id: UUID, date_from: str, date_to: str
    ) -> list[SubscriptionSchedule]:
        """Every running subscription with its charge days in `[date_from, date_to]`."""
        ...


class LoanTermsReader(Protocol):
    async def loans(self, user_id: UUID) -> list[LoanTerms]: ...
