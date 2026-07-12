"""Two-tier QROS research agent pipeline."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any, Protocol, TypeVar

from pydantic import BaseModel

from qros.agent.models import AnomalyScan, ResearchIdea, SymbolContext
from qros.agent.prompts import SCAN_SYSTEM, THESIS_SYSTEM, format_context, thesis_instruction
from qros.news import NewsProvider, NullNewsProvider

logger = logging.getLogger(__name__)

T = TypeVar("T", bound=BaseModel)


class ContextProvider(Protocol):
    """Supplies market context for a symbol."""

    def get_context(self, symbol: str) -> SymbolContext: ...


class JournalRepository(Protocol):
    """Persists research ideas."""

    def save(self, idea: ResearchIdea) -> int: ...


class ResponsesClient(Protocol):
    """The slice of the OpenAI Responses client the agent uses."""

    def parse(self, **kwargs: Any) -> Any: ...


@dataclass(frozen=True)
class AgentConfig:
    """Tunable knobs for the two-tier pipeline."""

    scan_model: str = "gpt-5.4-mini"
    thesis_model: str = "gpt-5.5"
    scan_effort: str = "low"
    thesis_effort: str = "medium"
    scan_confidence_threshold: float = 0.65
    idea_confidence_threshold: float = 0.60
    min_reward_risk: float = 2.0


class ResearchAgent:
    """Generates research ideas from a watchlist using scan-then-escalate."""

    def __init__(
        self,
        responses: ResponsesClient,
        context_provider: ContextProvider,
        journal: JournalRepository,
        config: AgentConfig | None = None,
        news_provider: NewsProvider | None = None,
    ) -> None:
        self._responses = responses
        self._context = context_provider
        self._journal = journal
        self._config = config or AgentConfig()
        self._news = news_provider or NullNewsProvider()

    def run_watchlist(self, symbols: list[str]) -> list[ResearchIdea]:
        """Run the full pipeline over a watchlist and persist surviving ideas."""
        ideas: list[ResearchIdea] = []
        for symbol in symbols:
            try:
                idea = self._process_symbol(symbol)
            except Exception:
                logger.exception("Failed processing %s", symbol)
                continue
            if idea is not None:
                self._journal.save(idea)
                ideas.append(idea)
        logger.info("Watchlist run produced %d idea(s) from %d symbol(s)", len(ideas), len(symbols))
        return ideas

    def scan_symbol(self, ctx: SymbolContext) -> AnomalyScan | None:
        """Tier 1: cheap anomaly screen. Returns None on refusal."""
        return self._call(
            model=self._config.scan_model,
            effort=self._config.scan_effort,
            system=SCAN_SYSTEM,
            user=format_context(ctx),
            schema=AnomalyScan,
        )

    def generate_thesis(self, ctx: SymbolContext, scan: AnomalyScan) -> ResearchIdea | None:
        """Tier 2: full thesis for a flagged symbol. Returns None on refusal."""
        user = f"{format_context(ctx)}\n\n{thesis_instruction(scan.catalyst)}"
        return self._call(
            model=self._config.thesis_model,
            effort=self._config.thesis_effort,
            system=THESIS_SYSTEM,
            user=user,
            schema=ResearchIdea,
        )

    def _process_symbol(self, symbol: str) -> ResearchIdea | None:
        ctx = self._context.get_context(symbol)
        if not ctx.news:
            ctx.news = self._news.get_news(symbol)

        scan = self.scan_symbol(ctx)
        if scan is None:
            logger.debug("%s: scan refused or empty", symbol)
            return None
        if not scan.is_anomaly or scan.confidence < self._config.scan_confidence_threshold:
            logger.debug(
                "%s: not escalated (anomaly=%s, conf=%.2f)",
                symbol,
                scan.is_anomaly,
                scan.confidence,
            )
            return None

        idea = self.generate_thesis(ctx, scan)
        if idea is None:
            return None
        if ctx.news:
            object.__setattr__(idea, "news", ctx.news)
        return idea if self._idea_passes_filters(symbol, idea) else None

    def _idea_passes_filters(self, symbol: str, idea: ResearchIdea) -> bool:
        if idea.confidence < self._config.idea_confidence_threshold:
            logger.debug("%s: idea below confidence floor (%.2f)", symbol, idea.confidence)
            return False
        if idea.reward_risk_ratio < self._config.min_reward_risk:
            logger.debug("%s: reward/risk too low (%.2f)", symbol, idea.reward_risk_ratio)
            return False
        return True

    def _call(
        self,
        *,
        model: str,
        effort: str,
        system: str,
        user: str,
        schema: type[T],
    ) -> T | None:
        """Single Responses API call with strict Structured Outputs."""
        response = self._responses.parse(
            model=model,
            reasoning={"effort": effort},
            input=[
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            text_format=schema,
        )
        if _is_refusal(response):
            logger.warning("Model %s refused for schema %s", model, schema.__name__)
            return None
        parsed = getattr(response, "output_parsed", None)
        if parsed is None:
            logger.warning("Model %s returned no parsed output", model)
            return None
        return parsed  # type: ignore[no-any-return]


def _is_refusal(response: Any) -> bool:
    """Detect an OpenAI refusal content block."""
    for item in getattr(response, "output", None) or []:
        for block in getattr(item, "content", None) or []:
            if getattr(block, "type", None) == "refusal":
                return True
    return bool(getattr(response, "refusal", None))
