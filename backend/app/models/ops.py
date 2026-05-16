import uuid
from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import Date, DateTime, ForeignKey, Index, Numeric, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.types import JSON

from app.core.database import Base

JsonType = JSON().with_variant(JSONB, "postgresql")


def now_utc() -> datetime:
    return datetime.now(UTC)


class TenantMixin:
    merchant_id: Mapped[str] = mapped_column(String(64), index=True)


class ProvenanceMixin(TenantMixin):
    source: Mapped[str] = mapped_column(String(32), index=True)
    source_record_id: Mapped[str] = mapped_column(String(256), index=True)
    ingestion_timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc)
    raw_payload_id: Mapped[str] = mapped_column(ForeignKey("raw_payloads.id"), index=True)
    provenance: Mapped[dict[str, Any]] = mapped_column(JsonType, default=dict)


class Merchant(Base):
    __tablename__ = "merchants"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    name: Mapped[str] = mapped_column(String(255))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc)


class ConnectorAccount(Base, TenantMixin):
    __tablename__ = "connector_accounts"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    source: Mapped[str] = mapped_column(String(32), index=True)
    status: Mapped[str] = mapped_column(String(32), default="configured")
    config: Mapped[dict[str, Any]] = mapped_column(JsonType, default=dict)
    rate_limit_state: Mapped[dict[str, Any]] = mapped_column(JsonType, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc)

    __table_args__ = (UniqueConstraint("merchant_id", "source", name="uq_connector_merchant_source"),)


class SyncRun(Base, TenantMixin):
    __tablename__ = "sync_runs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    source: Mapped[str] = mapped_column(String(32), index=True)
    mode: Mapped[str] = mapped_column(String(16), default="live")
    status: Mapped[str] = mapped_column(String(32), default="running")
    cursor_start: Mapped[str | None] = mapped_column(String(512))
    cursor_end: Mapped[str | None] = mapped_column(String(512))
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    error_summary: Mapped[str | None] = mapped_column(Text)


class RawPayload(Base, TenantMixin):
    __tablename__ = "raw_payloads"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    sync_run_id: Mapped[str] = mapped_column(ForeignKey("sync_runs.id"), index=True)
    source: Mapped[str] = mapped_column(String(32), index=True)
    source_object_type: Mapped[str] = mapped_column(String(64), index=True)
    source_record_id: Mapped[str] = mapped_column(String(256), index=True)
    fetched_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc)
    payload: Mapped[dict[str, Any]] = mapped_column(JsonType)

    __table_args__ = (
        UniqueConstraint(
            "merchant_id",
            "source",
            "source_object_type",
            "source_record_id",
            name="uq_raw_payload_source_record",
        ),
    )


class Customer(Base, ProvenanceMixin):
    __tablename__ = "customers"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    email: Mapped[str | None] = mapped_column(String(320), index=True)
    name: Mapped[str | None] = mapped_column(String(255))
    first_seen_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    __table_args__ = (UniqueConstraint("merchant_id", "source", "source_record_id", name="uq_customers_src"),)


class Product(Base, ProvenanceMixin):
    __tablename__ = "products"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    sku: Mapped[str | None] = mapped_column(String(128), index=True)
    title: Mapped[str] = mapped_column(String(255))

    __table_args__ = (UniqueConstraint("merchant_id", "source", "source_record_id", name="uq_products_src"),)


class Order(Base, ProvenanceMixin):
    __tablename__ = "orders"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    order_number: Mapped[str | None] = mapped_column(String(128), index=True)
    customer_email: Mapped[str | None] = mapped_column(String(320), index=True)
    product_sku: Mapped[str | None] = mapped_column(String(128), index=True)
    product_title: Mapped[str | None] = mapped_column(String(255))
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    gross_revenue: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=0)
    net_revenue: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=0)
    currency: Mapped[str] = mapped_column(String(8), default="INR")

    __table_args__ = (
        UniqueConstraint("merchant_id", "source", "source_record_id", name="uq_orders_src"),
        Index("ix_orders_merchant_date", "merchant_id", "occurred_at"),
    )


class Refund(Base, ProvenanceMixin):
    __tablename__ = "refunds"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    order_source_record_id: Mapped[str | None] = mapped_column(String(256), index=True)
    product_sku: Mapped[str | None] = mapped_column(String(128), index=True)
    product_title: Mapped[str | None] = mapped_column(String(255))
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=0)
    reason: Mapped[str | None] = mapped_column(Text)
    currency: Mapped[str] = mapped_column(String(8), default="INR")

    __table_args__ = (
        UniqueConstraint("merchant_id", "source", "source_record_id", name="uq_refunds_src"),
        Index("ix_refunds_merchant_date", "merchant_id", "occurred_at"),
    )


class Campaign(Base, ProvenanceMixin):
    __tablename__ = "campaigns"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    campaign_name: Mapped[str] = mapped_column(String(255), index=True)
    channel: Mapped[str] = mapped_column(String(64), default="meta")
    objective: Mapped[str | None] = mapped_column(String(128))

    __table_args__ = (UniqueConstraint("merchant_id", "source", "source_record_id", name="uq_campaigns_src"),)


class AdSpend(Base, ProvenanceMixin):
    __tablename__ = "ad_spend"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    campaign_source_record_id: Mapped[str] = mapped_column(String(256), index=True)
    campaign_name: Mapped[str] = mapped_column(String(255), index=True)
    date: Mapped[date] = mapped_column(Date, index=True)
    spend: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=0)
    impressions: Mapped[int] = mapped_column(default=0)
    clicks: Mapped[int] = mapped_column(default=0)
    purchases: Mapped[int] = mapped_column(default=0)
    purchase_value: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=0)
    roas: Mapped[Decimal] = mapped_column(Numeric(8, 2), default=0)
    cac: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=0)
    audience_type: Mapped[str | None] = mapped_column(String(64))
    currency: Mapped[str] = mapped_column(String(8), default="INR")

    __table_args__ = (
        UniqueConstraint("merchant_id", "source", "source_record_id", name="uq_ad_spend_src"),
        Index("ix_ad_spend_merchant_date", "merchant_id", "date"),
    )


class SupportTicket(Base, ProvenanceMixin):
    __tablename__ = "support_tickets"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    subject: Mapped[str | None] = mapped_column(String(512))
    status: Mapped[str | None] = mapped_column(String(64), index=True)
    product_sku: Mapped[str | None] = mapped_column(String(128), index=True)
    product_title: Mapped[str | None] = mapped_column(String(255))
    topic: Mapped[str | None] = mapped_column(String(128), index=True)
    sentiment: Mapped[str | None] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    __table_args__ = (
        UniqueConstraint("merchant_id", "source", "source_record_id", name="uq_tickets_src"),
        Index("ix_tickets_merchant_created", "merchant_id", "created_at"),
    )


class MetricQueryRun(Base, TenantMixin):
    __tablename__ = "metric_query_runs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    tool_name: Mapped[str] = mapped_column(String(128), index=True)
    query_key: Mapped[str] = mapped_column(String(128), index=True)
    parameters: Mapped[dict[str, Any]] = mapped_column(JsonType, default=dict)
    result: Mapped[dict[str, Any]] = mapped_column(JsonType, default=dict)
    cited_rows: Mapped[list[dict[str, Any]]] = mapped_column(JsonType, default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc)


class Anomaly(Base, TenantMixin):
    __tablename__ = "anomalies"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    anomaly_type: Mapped[str] = mapped_column(String(128), index=True)
    title: Mapped[str] = mapped_column(String(255))
    severity: Mapped[str] = mapped_column(String(32), index=True)
    operational_priority_score: Mapped[int] = mapped_column(default=0, index=True)
    confidence: Mapped[Decimal] = mapped_column(Numeric(4, 2), default=0)
    signal_freshness: Mapped[str] = mapped_column(String(128), default="unknown")
    why_this_matters: Mapped[str] = mapped_column(Text)
    evidence_graph: Mapped[dict[str, Any]] = mapped_column(JsonType, default=dict)
    citations: Mapped[list[dict[str, Any]]] = mapped_column(JsonType, default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc)


class Recommendation(Base, TenantMixin):
    __tablename__ = "recommendations"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    anomaly_id: Mapped[str | None] = mapped_column(ForeignKey("anomalies.id"), index=True)
    category: Mapped[str] = mapped_column(String(64), index=True)
    title: Mapped[str] = mapped_column(String(255))
    recommended_action: Mapped[str] = mapped_column(Text)
    recommended_next_investigation: Mapped[str] = mapped_column(Text)
    estimated_weekly_impact: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=0)
    severity: Mapped[str] = mapped_column(String(32), index=True)
    operational_priority_score: Mapped[int] = mapped_column(default=0, index=True)
    confidence: Mapped[Decimal] = mapped_column(Numeric(4, 2), default=0)
    signal_freshness: Mapped[str] = mapped_column(String(128), default="unknown")
    why_this_matters: Mapped[str] = mapped_column(Text)
    evidence_graph: Mapped[dict[str, Any]] = mapped_column(JsonType, default=dict)
    citations: Mapped[list[dict[str, Any]]] = mapped_column(JsonType, default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc)

    anomaly: Mapped[Anomaly | None] = relationship()


class AgentRun(Base, TenantMixin):
    __tablename__ = "agent_runs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    agent_name: Mapped[str] = mapped_column(String(128), index=True)
    status: Mapped[str] = mapped_column(String(32), default="running")
    reasoning_summary: Mapped[str | None] = mapped_column(Text)
    output_snapshot: Mapped[dict[str, Any]] = mapped_column(JsonType, default=dict)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

