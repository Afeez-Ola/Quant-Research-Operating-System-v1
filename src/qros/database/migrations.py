from __future__ import annotations

from qros.config import flatten_assets
from qros.database.models import Asset, Base
from qros.database.session import get_engine, session_scope
from qros.warehouse.models import Base as WarehouseBase


def init_db(db_url: str | None = None) -> None:
    engine = get_engine(db_url)
    Base.metadata.create_all(engine)
    WarehouseBase.metadata.create_all(engine)


def seed_assets(db_url: str | None = None) -> None:
    with session_scope(db_url) as session:
        existing = {ticker for (ticker,) in session.query(Asset.ticker).all()}
        for ticker, asset_class in flatten_assets():
            if ticker not in existing:
                session.add(
                    Asset(
                        ticker=ticker,
                        name=ticker,
                        asset_class=asset_class,
                        source="yahoo",
                    )
                )


def init_and_seed(db_url: str | None = None) -> None:
    init_db(db_url)
    seed_assets(db_url)
