from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    JSON,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

PRICE_NUMERIC = Numeric(18, 6)


class Base(DeclarativeBase):
    pass


class TimestampMixin:
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime,
        default=datetime.utcnow,
        onupdate=datetime.utcnow,
    )


class Symbol(TimestampMixin, Base):
    __tablename__ = "symbols"
    __table_args__ = (UniqueConstraint("ticker", "source", name="uq_symbol_ticker_source"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    ticker: Mapped[str] = mapped_column(String(32), index=True)
    name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    asset_class: Mapped[str] = mapped_column(String(64), index=True)
    exchange: Mapped[str | None] = mapped_column(String(64), nullable=True)
    sector: Mapped[str | None] = mapped_column(String(128), nullable=True)
    currency: Mapped[str | None] = mapped_column(String(16), nullable=True)
    source: Mapped[str] = mapped_column(String(64), default="qros")

    candles: Mapped[list[OhlcvCandle]] = relationship(back_populates="symbol")


class OhlcvCandle(TimestampMixin, Base):
    __tablename__ = "ohlcv_candles"
    __table_args__ = (
        UniqueConstraint("symbol_id", "timestamp", "interval", "source", name="uq_ohlcv_identity"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    symbol_id: Mapped[int] = mapped_column(ForeignKey("symbols.id"), index=True)
    timestamp: Mapped[datetime] = mapped_column(DateTime, index=True)
    interval: Mapped[str] = mapped_column(String(16), default="1d")
    open: Mapped[Decimal | None] = mapped_column(PRICE_NUMERIC, nullable=True)
    high: Mapped[Decimal | None] = mapped_column(PRICE_NUMERIC, nullable=True)
    low: Mapped[Decimal | None] = mapped_column(PRICE_NUMERIC, nullable=True)
    close: Mapped[Decimal | None] = mapped_column(PRICE_NUMERIC, nullable=True)
    adjusted_close: Mapped[Decimal | None] = mapped_column(PRICE_NUMERIC, nullable=True)
    volume: Mapped[float | None] = mapped_column(Float, nullable=True)
    quality_flag: Mapped[str] = mapped_column(String(32), default="ok")
    source: Mapped[str] = mapped_column(String(64), default="yahoo")

    symbol: Mapped[Symbol] = relationship(back_populates="candles")


class Fundamental(TimestampMixin, Base):
    __tablename__ = "fundamentals"
    __table_args__ = (UniqueConstraint("symbol_id", "period_end", "metric", name="uq_fundamental"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    symbol_id: Mapped[int] = mapped_column(ForeignKey("symbols.id"), index=True)
    period_end: Mapped[date] = mapped_column(Date, index=True)
    metric: Mapped[str] = mapped_column(String(128), index=True)
    value: Mapped[Decimal | None] = mapped_column(Numeric(24, 6), nullable=True)
    source: Mapped[str] = mapped_column(String(64), default="sec")


class MacroIndicator(TimestampMixin, Base):
    __tablename__ = "macro_indicators"
    __table_args__ = (UniqueConstraint("series_id", "date", "source", name="uq_macro_series_date"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    series_id: Mapped[str] = mapped_column(String(64), index=True)
    name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    date: Mapped[date] = mapped_column(Date, index=True)
    value: Mapped[float | None] = mapped_column(Float, nullable=True)
    quality_flag: Mapped[str] = mapped_column(String(32), default="ok")
    source: Mapped[str] = mapped_column(String(64), default="fred")


class Feature(TimestampMixin, Base):
    __tablename__ = "features"
    __table_args__ = (UniqueConstraint("symbol_id", "date", "name", name="uq_feature"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    symbol_id: Mapped[int] = mapped_column(ForeignKey("symbols.id"), index=True)
    date: Mapped[date] = mapped_column(Date, index=True)
    name: Mapped[str] = mapped_column(String(128), index=True)
    value: Mapped[float | None] = mapped_column(Float, nullable=True)
    quality_flag: Mapped[str] = mapped_column(String(32), default="ok")


class ResearchJournalEntry(TimestampMixin, Base):
    __tablename__ = "research_journal"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    symbol_id: Mapped[int | None] = mapped_column(ForeignKey("symbols.id"), nullable=True, index=True)
    symbol: Mapped[str] = mapped_column(String(32), index=True)
    action: Mapped[str] = mapped_column(String(16))
    thesis: Mapped[str] = mapped_column(Text)
    rationale: Mapped[str] = mapped_column(Text)
    confidence: Mapped[float] = mapped_column(Float)
    anomaly_type: Mapped[str | None] = mapped_column(String(128), nullable=True)
    status: Mapped[str] = mapped_column(String(32), default="open")
    metadata_json: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)


class ModelVersion(TimestampMixin, Base):
    __tablename__ = "model_versions"
    __table_args__ = (UniqueConstraint("model_name", "version", name="uq_model_version"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    model_name: Mapped[str] = mapped_column(String(128), index=True)
    version: Mapped[str] = mapped_column(String(64), index=True)
    model_type: Mapped[str] = mapped_column(String(64))
    metrics_json: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    artifact_uri: Mapped[str | None] = mapped_column(String(512), nullable=True)
    is_active: Mapped[bool] = mapped_column(default=False)


class PortfolioHolding(TimestampMixin, Base):
    __tablename__ = "portfolio_holdings"
    __table_args__ = (UniqueConstraint("portfolio_id", "symbol_id", "as_of_date", name="uq_holding"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    portfolio_id: Mapped[str] = mapped_column(String(64), index=True)
    symbol_id: Mapped[int] = mapped_column(ForeignKey("symbols.id"), index=True)
    as_of_date: Mapped[date] = mapped_column(Date, index=True)
    quantity: Mapped[Decimal] = mapped_column(Numeric(24, 8))
    market_value: Mapped[Decimal] = mapped_column(Numeric(24, 6))
    cost_basis: Mapped[Decimal | None] = mapped_column(Numeric(24, 6), nullable=True)
    pnl: Mapped[Decimal | None] = mapped_column(Numeric(24, 6), nullable=True)
    weight: Mapped[float | None] = mapped_column(Float, nullable=True)
