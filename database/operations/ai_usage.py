"""Persistence for actual AI usage and internal estimated cost."""

from typing import Any, Mapping

from sqlalchemy.engine import Connection

from database.db import engine, text


def insert_ai_usage_event(
    conn: Connection,
    *,
    user_id: int,
    operation: str,
    model_id: int | None,
    model_name: str | None,
    credit_transaction_id: int | None,
    credit_amount: int,
    input_tokens: int | None,
    output_tokens: int | None,
    latency_ms: int | None,
    api_attempts: int,
    api_failures: int,
    retry_count: int,
    estimated_cost: float | None,
    truncated: bool,
    status: str,
    error_message: str | None,
) -> int:
    result = conn.execute(
        text("""
            INSERT INTO ai_usage_events (
                user_id,
                operation,
                model_id,
                model_name,
                credit_transaction_id,
                credit_amount,
                input_tokens,
                output_tokens,
                total_tokens,
                latency_ms,
                api_attempts,
                api_failures,
                retry_count,
                estimated_cost,
                truncated,
                status,
                error_message
            )
            VALUES (
                :user_id,
                :operation,
                :model_id,
                :model_name,
                :credit_transaction_id,
                :credit_amount,
                :input_tokens,
                :output_tokens,
                :total_tokens,
                :latency_ms,
                :api_attempts,
                :api_failures,
                :retry_count,
                :estimated_cost,
                :truncated,
                :status,
                :error_message
            )
            RETURNING usage_event_id
        """),
        {
            "user_id": user_id,
            "operation": operation,
            "model_id": model_id,
            "model_name": model_name,
            "credit_transaction_id": credit_transaction_id,
            "credit_amount": credit_amount,
            "input_tokens": input_tokens,
            "output_tokens": output_tokens,
            "total_tokens": (
                (input_tokens or 0) + (output_tokens or 0)
                if input_tokens is not None or output_tokens is not None
                else None
            ),
            "latency_ms": latency_ms,
            "api_attempts": api_attempts,
            "api_failures": api_failures,
            "retry_count": retry_count,
            "estimated_cost": estimated_cost,
            "truncated": truncated,
            "status": status,
            "error_message": error_message,
        },
    )
    return int(result.scalar_one())


def record_ai_usage(
    *,
    user_id: int,
    operation: str,
    stats: Mapping[str, Any],
    credit_transaction_id: int | None,
    credit_amount: int,
    model_id: int | None,
    estimated_cost: float | None,
    status: str = "success",
    error_message: str | None = None,
) -> int:
    """Commit one model invocation to the usage ledger."""
    with engine.begin() as conn:
        return insert_ai_usage_event(
            conn,
            user_id=user_id,
            operation=operation,
            model_id=model_id,
            model_name=stats.get("model_name"),
            credit_transaction_id=credit_transaction_id,
            credit_amount=credit_amount,
            input_tokens=stats.get("input_tokens"),
            output_tokens=stats.get("output_tokens"),
            latency_ms=stats.get("latency_ms"),
            api_attempts=int(stats.get("api_attempts") or 1),
            api_failures=int(stats.get("api_failures") or 0),
            retry_count=max(0, int(stats.get("api_attempts") or 1) - 1),
            estimated_cost=estimated_cost,
            truncated=bool(stats.get("truncated")),
            status=status,
            error_message=error_message,
        )
