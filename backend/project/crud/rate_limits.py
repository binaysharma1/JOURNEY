from datetime import UTC, datetime, timedelta

from sqlalchemy import case, delete
from sqlalchemy.dialects.postgresql import insert as postgresql_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.exc import SQLAlchemyError
from sqlmodel import Session

from backend.demo.models.rate_limits import RateLimitBucket


def consume_rate_limit_buckets(
    session: Session,
    scope_hashes: list[str],
    max_requests_per_scope: list[int],
    window_seconds: int,
) -> list[tuple[int, datetime]]:
    if len(scope_hashes) != len(max_requests_per_scope):
        raise ValueError("Every rate-limit scope must have a matching limit")

    now = datetime.now(UTC)
    new_reset_at = now + timedelta(seconds=window_seconds)
    session.exec(
        delete(RateLimitBucket).where(
            RateLimitBucket.reset_at < now - timedelta(days=1)
        )
    )

    dialect_name = session.get_bind().dialect.name
    if dialect_name == "postgresql":
        insert = postgresql_insert
    elif dialect_name == "sqlite":
        insert = sqlite_insert
    else:
        raise RuntimeError(f"Unsupported rate-limit database: {dialect_name}")

    results: list[tuple[int, datetime]] = []
    try:
        for scope_hash, max_requests in zip(
            scope_hashes,
            max_requests_per_scope,
            strict=True,
        ):
            statement = insert(RateLimitBucket).values(
                scope_hash=scope_hash,
                attempts=1,
                reset_at=new_reset_at,
            )
            statement = statement.on_conflict_do_update(
                index_elements=[RateLimitBucket.scope_hash],
                set_={
                    "attempts": case(
                        (RateLimitBucket.reset_at <= now, 1),
                        (
                            RateLimitBucket.attempts < max_requests + 1,
                            RateLimitBucket.attempts + 1,
                        ),
                        else_=max_requests + 1,
                    ),
                    "reset_at": case(
                        (RateLimitBucket.reset_at <= now, new_reset_at),
                        else_=RateLimitBucket.reset_at,
                    ),
                },
            ).returning(RateLimitBucket.attempts, RateLimitBucket.reset_at)
            attempts, reset_at = session.exec(statement).one()
            if reset_at.tzinfo is None:
                reset_at = reset_at.replace(tzinfo=UTC)
            results.append((attempts, reset_at))

        session.commit()
    except SQLAlchemyError:
        session.rollback()
        raise

    return results
