"""Load research journal entries for dashboard trade approval."""

from __future__ import annotations

from sqlalchemy import desc, select

from qros.agent.models import Action, ResearchIdea
from qros.dashboard.journal_utils import journal_entry_to_idea
from qros.database.session import session_scope
from qros.warehouse.models import ResearchJournalEntry


def load_open_research_ideas(*, symbol: str | None = None, limit: int = 20) -> list[tuple[int, ResearchIdea]]:
    """Return open journal ideas as ``(journal_id, idea)`` pairs."""

    with session_scope() as session:
        statement = (
            select(ResearchJournalEntry)
            .where(ResearchJournalEntry.status == "open")
            .order_by(desc(ResearchJournalEntry.created_at), desc(ResearchJournalEntry.id))
            .limit(limit)
        )
        if symbol:
            statement = statement.where(ResearchJournalEntry.symbol == symbol.upper())
        rows = list(session.scalars(statement))
    ideas: list[tuple[int, ResearchIdea]] = []
    for row in rows:
        idea = journal_entry_to_idea(row)
        if idea.action == Action.HOLD:
            continue
        ideas.append((int(row.id), idea))
    return ideas
