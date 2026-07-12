"""Daily scheduling for the research agent."""

from __future__ import annotations

import logging
import os
from typing import cast

from qros.agent.agent import AgentConfig, ResearchAgent, ResponsesClient

logger = logging.getLogger(__name__)

DEFAULT_WATCHLIST = ["AAPL", "MSFT", "GOOGL", "TSLA", "NVDA", "AMZN", "META"]


def build_agent() -> ResearchAgent:
    """Construct an agent backed by the live OpenAI client and warehouse."""
    from openai import OpenAI

    from qros.agent.providers import WarehouseContextProvider, WarehouseJournal
    from qros.news import YahooFinanceNewsProvider

    client = OpenAI()
    return ResearchAgent(
        responses=cast(ResponsesClient, client.responses),
        context_provider=WarehouseContextProvider(),
        journal=WarehouseJournal(),
        config=AgentConfig(),
        news_provider=YahooFinanceNewsProvider(),
    )


def run_once(watchlist: list[str] | None = None) -> int:
    """Run a single watchlist pass. Returns the number of ideas produced."""
    if os.environ.get("QROS_OFFLINE") == "1":
        logger.warning("QROS_OFFLINE=1 set; skipping live agent run")
        return 0
    agent = build_agent()
    ideas = agent.run_watchlist(watchlist or DEFAULT_WATCHLIST)
    return len(ideas)


def start_scheduler():
    """Start the background scheduler. Daily 04:00 UTC, Monday to Friday."""
    from apscheduler.schedulers.background import BackgroundScheduler
    from apscheduler.triggers.cron import CronTrigger

    scheduler = BackgroundScheduler(timezone="UTC")
    scheduler.add_job(
        run_once,
        trigger=CronTrigger(day_of_week="mon-fri", hour=4, minute=0, timezone="UTC"),
        id="research_agent_daily",
        max_instances=1,
        coalesce=True,
    )
    scheduler.start()
    logger.info("Research agent scheduled for 04:00 UTC on weekdays")
    return scheduler
