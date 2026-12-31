"""Credit-only operation accounting service.

There are no subscriptions or payments. Every operation is reserved, recorded,
and committed through this service. Unlimited accounts reserve zero credits,
are never blocked, and never change balance; their real model usage and
internal estimated cost are still persisted.
"""

from dataclasses import dataclass
from typing import Any, Iterable, Mapping

from config.settings import settings
from database.operations.ai_usage import record_ai_usage
from database.operations.credits import (
    UNLIMITED_ENTITLEMENT,
    CreditReservation,
    get_credit_account,
    release_operation,
    reserve_operation,
)
from database.operations.llm_models import get_or_create_model

PROVIDER = "google-ai-studio"


@dataclass(frozen=True)
class CreditSummary:
    credit_entitlement: str
    available_credits: int | None


def get_account_credits(user_id: int) -> CreditSummary:
    account = get_credit_account(user_id)
    return CreditSummary(
        credit_entitlement=account.entitlement,
        available_credits=(
            None
            if account.entitlement == UNLIMITED_ENTITLEMENT
            else account.available_credits
        ),
    )


def reserve_credit(
    user_id: int,
    operation: str,
    *,
    reference_type: str | None = None,
    reference_id: int | None = None,
) -> CreditReservation:
    return reserve_operation(
        user_id,
        operation,
        reference_type=reference_type,
        reference_id=reference_id,
    )


def _model_id_for(model_name: str | None) -> int | None:
    if not model_name:
        return None
    return get_or_create_model(provider=PROVIDER, name=model_name)


def commit_operation(
    reservation: CreditReservation,
    *,
    usage: Iterable[Mapping[str, Any]] = (),
    fallback_model_name: str | None = None,
    default_status: str | None = None,
) -> list[int]:
    """Record actual usage and mark the reservation complete.

    A reused analysis produces no model invocation, so an empty `usage` list
    writes a single zero-token event with status `reused`. The ledger row and
    ai_usage_events row then both account for the operation.
    """
    events = list(usage)
    if not events:
        events = [{}]

    event_ids: list[int] = []
    credit_amount = abs(reservation.amount)
    for stats in events:
        model_name = stats.get("model_name") or fallback_model_name
        input_tokens = stats.get("input_tokens")
        output_tokens = stats.get("output_tokens")
        estimated_cost = settings.estimate_ai_cost(
            int(input_tokens or 0),
            int(output_tokens or 0),
        )
        if stats.get("estimated_cost") is not None:
            estimated_cost = stats["estimated_cost"]

        event_ids.append(
            record_ai_usage(
                user_id=reservation.user_id,
                operation=reservation.operation,
                stats=stats,
                credit_transaction_id=reservation.transaction_id,
                credit_amount=credit_amount,
                model_id=_model_id_for(model_name),
                estimated_cost=estimated_cost,
                status=str(
                    stats.get("status")
                    or default_status
                    or ("success" if events != [{}] else "reused")
                ),
                error_message=stats.get("error_message"),
            )
        )
    return event_ids


def fail_operation(
    reservation: CreditReservation,
    *,
    reason: str,
    usage: Iterable[Mapping[str, Any]] = (),
    fallback_model_name: str | None = None,
) -> list[int]:
    """Release a failed operation and persist whatever usage was observed."""
    observed_usage = list(usage)
    try:
        if not observed_usage:
            return []
        return commit_operation(
            reservation,
            usage=observed_usage,
            fallback_model_name=fallback_model_name,
            default_status="failed",
        )
    finally:
        release_operation(reservation, reason=reason)
