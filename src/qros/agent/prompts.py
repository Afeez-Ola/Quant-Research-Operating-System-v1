"""Prompt construction for the research agent."""

from __future__ import annotations

from qros.agent.models import SymbolContext

SCAN_SYSTEM = (
    "You are a quant screening analyst. Decide whether the provided market "
    "context represents a tradeable anomaly worth deeper research. Be strict: "
    "most symbols on a normal day are not anomalies. Reason only from the "
    "context given; never assume facts that are not present. Assign a "
    "calibrated confidence, where 0.9 means you would stake real capital on "
    "the signal and 0.3 means it is borderline noise."
)

THESIS_SYSTEM = (
    "You are a senior quant research analyst writing an actionable single-name "
    "idea for a portfolio manager. Ground every claim in the provided context "
    "and the flagged catalyst; do not invent fundamentals, guidance, or news. "
    "Choose entry, target, and stop so the reward-to-risk is at least 2:1. "
    "State the bull case, the key risk, and what would invalidate the thesis. "
    "Keep the thesis under 180 words. If the setup does not justify a position, "
    "return action=hold with an honest low confidence."
)


def format_context(ctx: SymbolContext) -> str:
    """Render a SymbolContext into a compact, cache-friendly user message."""
    lines: list[str] = [
        f"Symbol: {ctx.symbol}",
        f"Current price: {ctx.current_price:.2f}",
        (
            f"21-day forecast: {ctx.forecast_price:.2f} "
            f"(sd {ctx.forecast_std:.2f}, confidence {ctx.forecast_confidence:.2f}, "
            f"deviation {ctx.forecast_deviation_pct:+.1f}%)"
        ),
    ]
    if ctx.week52_high is not None and ctx.week52_low is not None:
        lines.append(f"52-week range: {ctx.week52_low:.2f} to {ctx.week52_high:.2f}")
    if ctx.earnings_date is not None:
        eps = (
            f"est {ctx.eps_estimate}, prior {ctx.eps_prior}"
            if ctx.eps_estimate is not None
            else "no estimate"
        )
        lines.append(f"Earnings: {ctx.earnings_date.isoformat()} ({eps})")
    if ctx.sentiment_score is not None:
        summary = ctx.news_summary or "no summary"
        lines.append(f"News sentiment: {ctx.sentiment_score:+.2f} ({summary})")
    if ctx.news:
        lines.append("Recent headlines:")
        for item in ctx.news[:5]:
            source = f" ({item.source})" if item.source else ""
            published = (
                f" {item.published_at.date().isoformat()}"
                if item.published_at is not None
                else ""
            )
            url = f" - {item.url}" if item.url else ""
            lines.append(f"- {item.title}{source}{published}{url}")
    macro: list[str] = []
    if ctx.vix is not None:
        macro.append(f"VIX {ctx.vix:.1f}")
    if ctx.ten_year_yield is not None:
        macro.append(f"10Y yield {ctx.ten_year_yield:.2f}%")
    if macro:
        lines.append("Macro: " + ", ".join(macro))
    return "\n".join(lines)


def thesis_instruction(catalyst: str) -> str:
    """Extra user-turn instruction handed to the thesis model."""
    return (
        "Write the research idea. The screening pass flagged this catalyst: "
        f"{catalyst}. Size the trade with a reward-to-risk of at least 2:1."
    )
