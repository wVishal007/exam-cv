"""Credit wallet and append-only ledger operations.

The wallet row is a cache used for fast availability checks. The ledger is the
source of truth: every reservation, release, and committed operation appends an
immutable row. Unlimited accounts always reserve zero credits and are never
blocked, while their real model usage is still recorded separately.
"""

from dataclasses import dataclass
from typing import Any

from fastapi import HTTPException
from sqlalchemy.engine import Connection

from config.settings import settings
from database.db import engine, text

UNLIMITED_ENTITLEMENT = "unlimited"


@dataclass(frozen=True)
class CreditReservation:
    user_id: int
    operation: str
    transaction_id: int | None
    entitlement: str
    amount: int
    balance_after: int | None


@dataclass(frozen=True)
class CreditAccount:
    entitlement: str
    available_credits: int

    def as_response(self) -> dict[str, Any]:
        return {
            "credit_entitlement": self.entitlement,
            "available_credits": None
            if self.entitlement == UNLIMITED_ENTITLEMENT
            else self.available_credits,
        }


def _get_or_create_wallet(conn: Connection, user_id: int) -> dict[str, Any]:
    conn.execute(
        text("""
            INSERT INTO credit_wallets (user_id, entitlement, available_credits)
            VALUES (:user_id, :entitlement, :balance)
            ON CONFLICT (user_id) DO NOTHING
        """),
        {
            "user_id": user_id,
            "entitlement": settings.DEFAULT_CREDIT_ENTITLEMENT,
            "balance": settings.DEFAULT_CREDIT_BALANCE,
        },
    )
    row = conn.execute(
        text("""
            SELECT entitlement, available_credits
            FROM credit_wallets
            WHERE user_id = :user_id
        """),
        {"user_id": user_id},
    ).mappings().one()
    return dict(row)


def get_credit_account(user_id: int) -> CreditAccount:
    with engine.begin() as conn:
        wallet = _get_or_create_wallet(conn, user_id)
    return CreditAccount(
        entitlement=str(wallet["entitlement"]),
        available_credits=int(wallet["available_credits"]),
    )


def _append_ledger(
    conn: Connection,
    *,
    user_id: int,
    operation: str,
    amount: int,
    balance_after: int,
    entitlement: str,
    reference_type: str | None,
    reference_id: int | None,
    description: str,
) -> int:
    result = conn.execute(
        text("""
            INSERT INTO credit_transactions (
                user_id,
                operation,
                amount,
                balance_after,
                entitlement,
                reference_type,
                reference_id,
                description
            )
            VALUES (
                :user_id,
                :operation,
                :amount,
                :balance_after,
                :entitlement,
                :reference_type,
                :reference_id,
                :description
            )
            RETURNING transaction_id
        """),
        {
            "user_id": user_id,
            "operation": operation,
            "amount": amount,
            "balance_after": balance_after,
            "entitlement": entitlement,
            "reference_type": reference_type,
            "reference_id": reference_id,
            "description": description,
        },
    )
    return int(result.scalar_one())


def reserve_operation(
    user_id: int,
    operation: str,
    *,
    reference_type: str | None = None,
    reference_id: int | None = None,
) -> CreditReservation:
    """Reserve an operation. Unlimited users are never charged or blocked."""
    cost = settings.credit_costs.get(operation, 0)
    with engine.begin() as conn:
        wallet = _get_or_create_wallet(conn, user_id)
        entitlement = str(wallet["entitlement"])
        balance = int(wallet["available_credits"])

        if entitlement == UNLIMITED_ENTITLEMENT:
            amount = 0
            description = f"{operation} reserved (unlimited entitlement)"
        else:
            if balance < cost:
                raise HTTPException(
                    status_code=402,
                    detail="Not enough credits to run this operation.",
                )
            amount = -cost
            balance -= cost
            conn.execute(
                text("""
                    UPDATE credit_wallets
                    SET available_credits = :balance, updated_at = CURRENT_TIMESTAMP
                    WHERE user_id = :user_id
                """),
                {"balance": balance, "user_id": user_id},
            )
            description = f"{operation} reserved"

        transaction_id = _append_ledger(
            conn,
            user_id=user_id,
            operation=f"{operation}:reserve",
            amount=amount,
            balance_after=balance,
            entitlement=entitlement,
            reference_type=reference_type,
            reference_id=reference_id,
            description=description,
        )
        return CreditReservation(
            user_id=user_id,
            operation=operation,
            transaction_id=transaction_id,
            entitlement=entitlement,
            amount=amount,
            balance_after=balance,
        )


def release_operation(
    reservation: CreditReservation,
    *,
    reason: str,
) -> None:
    """Release a failed reservation. Unlimited accounts still append a zero row."""
    with engine.begin() as conn:
        wallet = _get_or_create_wallet(conn, reservation.user_id)
        balance = int(wallet["available_credits"])
        amount = -reservation.amount if reservation.entitlement != UNLIMITED_ENTITLEMENT else 0
        if amount:
            balance += amount
            conn.execute(
                text("""
                    UPDATE credit_wallets
                    SET available_credits = :balance, updated_at = CURRENT_TIMESTAMP
                    WHERE user_id = :user_id
                """),
                {"balance": balance, "user_id": reservation.user_id},
            )
        _append_ledger(
            conn,
            user_id=reservation.user_id,
            operation=f"{reservation.operation}:release",
            amount=amount,
            balance_after=balance,
            entitlement=reservation.entitlement,
            reference_type="credit_reservation",
            reference_id=reservation.transaction_id,
            description=f"{reservation.operation} released: {reason}"[:500],
        )
