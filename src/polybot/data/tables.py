from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal
from typing import Any, ClassVar

from sqlalchemy import (
    JSON,
    BigInteger,
    Boolean,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    MetaData,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.engine import Dialect
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column
from sqlalchemy.types import TypeDecorator, TypeEngine

NAMING = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


class JSONDoc(TypeDecorator[Any]):
    """JSONB on PostgreSQL, JSON text on SQLite."""

    impl = JSON
    cache_ok = True

    def load_dialect_impl(self, dialect: Dialect) -> TypeEngine[Any]:
        return dialect.type_descriptor(JSONB() if dialect.name == "postgresql" else JSON())


class ExactDecimal(TypeDecorator[Decimal]):
    """NUMERIC on PostgreSQL; on SQLite a fixed-scale string, because SQLite would round decimals through float."""

    impl = Numeric
    cache_ok = True

    def __init__(self, precision: int, scale: int) -> None:
        super().__init__()
        self.precision, self.scale = precision, scale

    def load_dialect_impl(self, dialect: Dialect) -> TypeEngine[Any]:
        if dialect.name == "sqlite":
            return dialect.type_descriptor(String(self.precision + 4))
        return dialect.type_descriptor(Numeric(self.precision, self.scale))

    def process_bind_param(self, value: Any, dialect: Dialect) -> Any:
        if value is None or dialect.name != "sqlite":
            return value
        return format(Decimal(str(value)).quantize(Decimal(1).scaleb(-self.scale)), "f")

    def process_result_value(self, value: Any, dialect: Dialect) -> Decimal | None:
        if value is None:
            return None
        return value if isinstance(value, Decimal) else Decimal(str(value))


class UTCDateTime(TypeDecorator[datetime]):
    """TIMESTAMPTZ on PostgreSQL; on SQLite naive UTC text, always returned as an aware UTC datetime."""

    impl = DateTime(timezone=True)
    cache_ok = True

    def process_bind_param(self, value: Any, dialect: Dialect) -> Any:
        if isinstance(value, datetime) and dialect.name == "sqlite" and value.tzinfo is not None:
            return value.astimezone(UTC).replace(tzinfo=None)
        return value

    def process_result_value(self, value: Any, dialect: Dialect) -> datetime | None:
        if isinstance(value, datetime) and value.tzinfo is None:
            return value.replace(tzinfo=UTC)
        return value  # type: ignore[no-any-return]


MONEY = ExactDecimal(24, 8)
# SQLite only auto-increments an INTEGER PRIMARY KEY
BIGID = BigInteger().with_variant(Integer(), "sqlite")
TS = UTCDateTime()


class Base(DeclarativeBase):
    metadata = MetaData(naming_convention=NAMING)
    type_annotation_map: ClassVar[dict[Any, Any]] = {
        dict[str, Any]: JSONDoc(),
        list[Any]: JSONDoc(),
        Decimal: MONEY,
        datetime: TS,
    }


class Provider(Base):
    __tablename__ = "providers"
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    source: Mapped[str] = mapped_column(String(64))  # adapter / data source
    kind: Mapped[str] = mapped_column(String(16))  # prediction | sportsbook | exchange
    name: Mapped[str] = mapped_column(String(128))
    region: Mapped[str | None] = mapped_column(String(16))
    capabilities: Mapped[dict[str, Any]] = mapped_column(JSONDoc(), default=dict)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    updated_at: Mapped[datetime] = mapped_column(TS, server_default=func.now(), onupdate=func.now())


class CanonicalEvent(Base):
    __tablename__ = "canonical_events"
    id: Mapped[str] = mapped_column(String(96), primary_key=True)
    sport: Mapped[str] = mapped_column(String(32))
    league: Mapped[str] = mapped_column(String(16), index=True)
    home_team_id: Mapped[str] = mapped_column(String(32))
    away_team_id: Mapped[str] = mapped_column(String(32))
    roles_known: Mapped[bool] = mapped_column(Boolean, default=False)
    start_at: Mapped[datetime] = mapped_column(TS, index=True)
    start_exact: Mapped[bool] = mapped_column(Boolean, default=True)
    game_number: Mapped[int | None] = mapped_column(Integer)
    title: Mapped[str] = mapped_column(String(256))
    status: Mapped[str] = mapped_column(String(16), default="scheduled")
    confidence: Mapped[Decimal] = mapped_column(ExactDecimal(4, 2), default=Decimal(1))
    reasons: Mapped[list[Any]] = mapped_column(JSONDoc(), default=list)
    updated_at: Mapped[datetime] = mapped_column(TS, server_default=func.now(), onupdate=func.now())


class ProviderEventRow(Base):
    __tablename__ = "provider_events"
    __table_args__ = (UniqueConstraint("provider", "external_id"),)
    id: Mapped[int] = mapped_column(BIGID, primary_key=True, autoincrement=True)
    provider: Mapped[str] = mapped_column(String(64), ForeignKey("providers.id"))
    external_id: Mapped[str] = mapped_column(String(160))
    league: Mapped[str] = mapped_column(String(16))
    title: Mapped[str] = mapped_column(String(256))
    participants: Mapped[list[Any]] = mapped_column(JSONDoc(), default=list)
    start_at: Mapped[datetime] = mapped_column(TS)
    start_precision: Mapped[str] = mapped_column(String(8))
    canonical_event_id: Mapped[str | None] = mapped_column(String(96), ForeignKey("canonical_events.id"), index=True)
    url: Mapped[str | None] = mapped_column(Text)
    updated_at: Mapped[datetime] = mapped_column(TS, server_default=func.now(), onupdate=func.now())


class RuleSetRow(Base):
    __tablename__ = "rule_sets"
    __table_args__ = (UniqueConstraint("provider", "version"),)
    id: Mapped[int] = mapped_column(BIGID, primary_key=True, autoincrement=True)
    provider: Mapped[str] = mapped_column(String(64))
    version: Mapped[str] = mapped_column(String(32))
    text_hash: Mapped[str] = mapped_column(String(32))
    url: Mapped[str | None] = mapped_column(Text)
    text: Mapped[str] = mapped_column(Text)
    fields: Mapped[dict[str, Any]] = mapped_column(JSONDoc())
    created_at: Mapped[datetime] = mapped_column(TS, server_default=func.now())


class MarketRow(Base):
    __tablename__ = "markets"
    __table_args__ = (UniqueConstraint("provider", "external_id"),)
    id: Mapped[int] = mapped_column(BIGID, primary_key=True, autoincrement=True)
    provider: Mapped[str] = mapped_column(String(64), ForeignKey("providers.id"))
    external_id: Mapped[str] = mapped_column(String(160))
    external_event_id: Mapped[str] = mapped_column(String(160))
    market_type: Mapped[str] = mapped_column(String(32))
    period: Mapped[str] = mapped_column(String(16))
    line: Mapped[Decimal | None] = mapped_column(ExactDecimal(12, 4))
    line_unit: Mapped[str | None] = mapped_column(String(16))
    url: Mapped[str | None] = mapped_column(Text)
    title: Mapped[str] = mapped_column(String(256), default="")
    status: Mapped[str] = mapped_column(String(16), default="open")
    rules_version: Mapped[str] = mapped_column(String(32))
    data: Mapped[dict[str, Any]] = mapped_column(JSONDoc())  # codec-encoded ProviderMarket
    updated_at: Mapped[datetime] = mapped_column(TS, server_default=func.now(), onupdate=func.now())


class OutcomeRow(Base):
    __tablename__ = "outcomes"
    __table_args__ = (UniqueConstraint("market_id", "external_outcome_id"),)
    id: Mapped[int] = mapped_column(BIGID, primary_key=True, autoincrement=True)
    market_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("markets.id", ondelete="CASCADE"))
    external_outcome_id: Mapped[str] = mapped_column(String(160))
    label: Mapped[str] = mapped_column(String(128))
    selection_key: Mapped[str | None] = mapped_column(String(64))
    description: Mapped[str | None] = mapped_column(String(256))


class MarketMapping(Base):
    __tablename__ = "market_mappings"
    id: Mapped[int] = mapped_column(BIGID, primary_key=True, autoincrement=True)
    market_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("markets.id", ondelete="CASCADE"), unique=True)
    canonical_event_id: Mapped[str] = mapped_column(String(96), ForeignKey("canonical_events.id"))
    canonical_market_key: Mapped[str] = mapped_column(String(192), index=True)
    rules_version: Mapped[str] = mapped_column(String(32))
    params: Mapped[dict[str, Any]] = mapped_column(JSONDoc())
    params_fingerprint: Mapped[str] = mapped_column(String(32))
    status: Mapped[str] = mapped_column(String(16), index=True)
    reasons: Mapped[list[Any]] = mapped_column(JSONDoc(), default=list)
    approved_rules_version: Mapped[str | None] = mapped_column(String(32))
    approved_params: Mapped[dict[str, Any] | None] = mapped_column(JSONDoc())
    decided_by: Mapped[int | None] = mapped_column(BigInteger)
    decided_at: Mapped[datetime | None] = mapped_column(TS)
    decision_reason: Mapped[str | None] = mapped_column(Text)
    proposal: Mapped[dict[str, Any]] = mapped_column(JSONDoc())  # outcomes -> selections, space
    created_at: Mapped[datetime] = mapped_column(TS, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(TS, server_default=func.now(), onupdate=func.now())


class QuoteSnapshot(Base):
    """Raw-ish quote history for reproducibility and replay (bounded retention)."""

    __tablename__ = "quote_snapshots"
    __table_args__ = (Index("ix_quote_snapshots_lookup", "provider", "market_external_id", "source_at"),)
    id: Mapped[int] = mapped_column(BIGID, primary_key=True, autoincrement=True)
    venue_id: Mapped[str] = mapped_column(String(96))
    provider: Mapped[str] = mapped_column(String(64))
    market_external_id: Mapped[str] = mapped_column(String(160))
    outcome_external_id: Mapped[str] = mapped_column(String(160))
    status: Mapped[str] = mapped_column(String(16))
    best_price: Mapped[Decimal | None] = mapped_column(MONEY)
    source_at: Mapped[datetime] = mapped_column(TS)
    received_at: Mapped[datetime] = mapped_column(TS, index=True)
    sequence: Mapped[int | None] = mapped_column(BigInteger)
    raw_hash: Mapped[str | None] = mapped_column(String(64))
    data: Mapped[dict[str, Any]] = mapped_column(JSONDoc())  # codec-encoded Quote


class Opportunity(Base):
    __tablename__ = "opportunities"
    __table_args__ = (
        UniqueConstraint("fingerprint", "revision"),
        Index("ix_opportunities_active", "status", "expires_at"),
    )
    id: Mapped[int] = mapped_column(BIGID, primary_key=True, autoincrement=True)
    fingerprint: Mapped[str] = mapped_column(String(40), index=True)
    revision: Mapped[int] = mapped_column(Integer, default=1)
    calc_version: Mapped[str] = mapped_column(String(32))
    canonical_market_key: Mapped[str] = mapped_column(String(192), index=True)
    canonical_event_id: Mapped[str] = mapped_column(String(96))
    route: Mapped[str] = mapped_column(String(32))
    verdict: Mapped[str] = mapped_column(String(16))
    status: Mapped[str] = mapped_column(String(16), default="active")
    budget: Mapped[Decimal] = mapped_column(MONEY)
    budget_currency: Mapped[str] = mapped_column(String(8))
    total_cost: Mapped[Decimal] = mapped_column(MONEY)
    min_profit: Mapped[Decimal] = mapped_column(MONEY)
    roi: Mapped[Decimal] = mapped_column(ExactDecimal(12, 6))
    signature: Mapped[str] = mapped_column(String(64))
    payload: Mapped[dict[str, Any]] = mapped_column(JSONDoc())
    snapshot_at: Mapped[datetime] = mapped_column(TS)
    expires_at: Mapped[datetime] = mapped_column(TS)
    closed_reason: Mapped[str | None] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(TS, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(TS, server_default=func.now(), onupdate=func.now())
    closed_at: Mapped[datetime | None] = mapped_column(TS)


class ScanRejection(Base):
    __tablename__ = "scan_rejections"
    id: Mapped[int] = mapped_column(BIGID, primary_key=True, autoincrement=True)
    canonical_market_key: Mapped[str] = mapped_column(String(192))
    reason: Mapped[str] = mapped_column(String(64), index=True)
    count: Mapped[int] = mapped_column(Integer)
    at: Mapped[datetime] = mapped_column(TS, server_default=func.now(), index=True)


class Subscription(Base):
    __tablename__ = "subscriptions"
    chat_id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    user_id: Mapped[int] = mapped_column(BigInteger)
    filters: Mapped[dict[str, Any]] = mapped_column(JSONDoc(), default=dict)
    budget: Mapped[Decimal] = mapped_column(MONEY)
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    premium_until: Mapped[datetime | None] = mapped_column(TS)  # US12: NULL or past = free plan
    language: Mapped[str] = mapped_column(String(2), default="en", server_default="en")  # US41: en | pl
    created_at: Mapped[datetime] = mapped_column(TS, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(TS, server_default=func.now(), onupdate=func.now())


class Payment(Base):
    """Successful premium payments (US12). ``charge_id`` makes processing idempotent."""

    __tablename__ = "payments"
    id: Mapped[int] = mapped_column(BIGID, primary_key=True, autoincrement=True)
    chat_id: Mapped[int] = mapped_column(BigInteger, index=True)
    user_id: Mapped[int] = mapped_column(BigInteger)
    provider: Mapped[str] = mapped_column(String(32))  # telegram_stars
    charge_id: Mapped[str] = mapped_column(String(128), unique=True)
    plan: Mapped[str] = mapped_column(String(16))
    days: Mapped[int] = mapped_column(Integer)
    amount: Mapped[int] = mapped_column(Integer)  # smallest unit of the currency (1 Star for XTR)
    currency: Mapped[str] = mapped_column(String(8))
    premium_until: Mapped[datetime] = mapped_column(TS)  # expiry after this payment
    created_at: Mapped[datetime] = mapped_column(TS, server_default=func.now())


class Outbox(Base):
    __tablename__ = "outbox"
    __table_args__ = (Index("ix_outbox_claim", "status", "next_attempt_at"),)
    id: Mapped[int] = mapped_column(BIGID, primary_key=True, autoincrement=True)
    opportunity_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("opportunities.id", ondelete="CASCADE"))
    revision: Mapped[int] = mapped_column(Integer, default=0)
    chat_id: Mapped[int] = mapped_column(BigInteger)
    text: Mapped[str | None] = mapped_column(Text)  # technical / admin notifications
    kind: Mapped[str] = mapped_column(String(16), default="signal")  # signal | update | close | tech
    dedup_key: Mapped[str] = mapped_column(String(128), unique=True)
    status: Mapped[str] = mapped_column(String(16), default="pending")  # pending|sent|failed|expired|uncertain
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    next_attempt_at: Mapped[datetime] = mapped_column(TS, server_default=func.now())
    lease_owner: Mapped[str | None] = mapped_column(String(64))
    lease_until: Mapped[datetime | None] = mapped_column(TS)
    expires_at: Mapped[datetime] = mapped_column(TS)
    message_id: Mapped[int | None] = mapped_column(BigInteger)
    last_error: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(TS, server_default=func.now())
    sent_at: Mapped[datetime | None] = mapped_column(TS)


class HiddenOpportunity(Base):
    __tablename__ = "hidden_opportunities"
    chat_id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    fingerprint: Mapped[str] = mapped_column(String(40), primary_key=True)
    at: Mapped[datetime] = mapped_column(TS, server_default=func.now())


class SystemFlag(Base):
    __tablename__ = "system_flags"
    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    value: Mapped[str] = mapped_column(Text)
    updated_by: Mapped[int | None] = mapped_column(BigInteger)
    updated_at: Mapped[datetime] = mapped_column(TS, server_default=func.now(), onupdate=func.now())


class TeamAlias(Base):
    __tablename__ = "team_aliases"
    __table_args__ = (UniqueConstraint("league", "alias"),)
    id: Mapped[int] = mapped_column(BIGID, primary_key=True, autoincrement=True)
    league: Mapped[str] = mapped_column(String(16))
    alias: Mapped[str] = mapped_column(String(128))
    team_id: Mapped[str] = mapped_column(String(32))
    added_by: Mapped[int | None] = mapped_column(BigInteger)
    created_at: Mapped[datetime] = mapped_column(TS, server_default=func.now())


class AdminAction(Base):
    __tablename__ = "admin_actions"
    id: Mapped[int] = mapped_column(BIGID, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(BigInteger)
    action: Mapped[str] = mapped_column(String(32))
    target: Mapped[str] = mapped_column(String(192))
    details: Mapped[dict[str, Any]] = mapped_column(JSONDoc(), default=dict)
    at: Mapped[datetime] = mapped_column(TS, server_default=func.now())


class SourceHealth(Base):
    """Last result of every data source and background job (US46)."""

    __tablename__ = "source_health"
    name: Mapped[str] = mapped_column(String(48), primary_key=True)
    interval_s: Mapped[int] = mapped_column(Integer)
    last_ok_at: Mapped[datetime | None] = mapped_column(TS)
    last_error_at: Mapped[datetime | None] = mapped_column(TS)
    last_error: Mapped[str | None] = mapped_column(String(300))
    failures: Mapped[int] = mapped_column(Integer, default=0)  # consecutive
    down_since: Mapped[datetime | None] = mapped_column(TS)  # admins were told at this moment
    reminded_at: Mapped[datetime | None] = mapped_column(TS)
    updated_at: Mapped[datetime] = mapped_column(TS, server_default=func.now())


class FollowedWallet(Base):
    """A Polymarket wallet a chat follows (US7)."""

    __tablename__ = "followed_wallets"
    __table_args__ = (UniqueConstraint("chat_id", "wallet"),)
    id: Mapped[int] = mapped_column(BIGID, primary_key=True, autoincrement=True)
    chat_id: Mapped[int] = mapped_column(BigInteger, index=True)
    wallet: Mapped[str] = mapped_column(String(42), index=True)
    label: Mapped[str | None] = mapped_column(String(64))
    min_usdc: Mapped[Decimal] = mapped_column(MONEY)
    created_at: Mapped[datetime] = mapped_column(TS, server_default=func.now())


class FollowedPlayer(Base):
    """A casino player (wallet) a chat follows (US34)."""

    __tablename__ = "followed_players"
    __table_args__ = (UniqueConstraint("chat_id", "player"),)
    id: Mapped[int] = mapped_column(BIGID, primary_key=True, autoincrement=True)
    chat_id: Mapped[int] = mapped_column(BigInteger, index=True)
    player: Mapped[str] = mapped_column(String(42))
    label: Mapped[str | None] = mapped_column(String(64))
    min_usd: Mapped[Decimal] = mapped_column(MONEY)
    created_at: Mapped[datetime] = mapped_column(TS, server_default=func.now())


class SeenTrade(Base):
    """Trades already turned into alerts, so restarts and overlapping polls never alert twice."""

    __tablename__ = "seen_trades"
    key: Mapped[str] = mapped_column(String(160), primary_key=True)  # "<source>:<tx>:<token>:<side>"
    at: Mapped[datetime] = mapped_column(TS, index=True)
