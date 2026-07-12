from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import create_engine
from sqlalchemy import inspect as inspect_database
from sqlalchemy.orm import Session

from qros.database.migrations import init_db
from qros.warehouse.models import Base, OhlcvCandle, PortfolioHolding, Symbol


def test_warehouse_models_create_and_store_decimal_money() -> None:
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)

    with Session(engine) as session:
        symbol = Symbol(ticker="AAPL", name="Apple Inc.", asset_class="equity", source="test")
        session.add(symbol)
        session.flush()
        session.add(
            OhlcvCandle(
                symbol_id=symbol.id,
                timestamp=datetime(2024, 1, 2),
                open=100.0,
                high=101.0,
                low=99.0,
                close=100.5,
                adjusted_close=100.5,
                volume=1_000_000,
            )
        )
        session.add(
            PortfolioHolding(
                portfolio_id="demo",
                symbol_id=symbol.id,
                as_of_date=date(2024, 1, 2),
                quantity=Decimal("10"),
                market_value=Decimal("1005.00"),
                cost_basis=Decimal("950.00"),
                pnl=Decimal("55.00"),
                weight=0.1,
            )
        )
        session.commit()

    with Session(engine) as session:
        holding = session.query(PortfolioHolding).one()
        assert holding.market_value == Decimal("1005.000000")
        assert holding.pnl == Decimal("55.000000")
        assert session.query(OhlcvCandle).count() == 1


def test_init_db_creates_agent_journal_table(tmp_path) -> None:
    db_url = f"sqlite:///{tmp_path / 'qros.db'}"

    engine = create_engine(db_url)
    init_db(db_url)

    assert "research_journal" in inspect_database(engine).get_table_names()
