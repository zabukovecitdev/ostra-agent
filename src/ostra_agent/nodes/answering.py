import logging
from typing import Any

from ostra_agent import llm
from ostra_agent.errors import UserFacingError
from ostra_agent.models import Answer, CodeBlock, GuideStep, Overview, PageNotes
from ostra_agent.nodes.code_blocks import format_code_blocks, pick_code_blocks
from ostra_agent.nodes.state import State
from ostra_agent.nodes.texts import clean_texts
from ostra_agent.prompts import WRITE_ANSWER_PROMPT_NAME

log = logging.getLogger(__name__)

GUIDE_MIN_STEPS = 3
GUIDE_MAX_STEPS = 7


def write_answer(state: State) -> dict[str, Any]:
    """Asks the model for one guide or summary from all page notes.

    If this step fails, the run continues and keeps the ranked links.

    Args:
        state: The graph state. The step reads `topic`, `page_notes` and `related_topics`.

    Returns:
        The update for `answer`. The value is None if there is no usable answer.
    """
    notes = state.get("page_notes", [])
    if not notes:
        return {"answer": None}
    try:
        draft = llm.ask(Answer, WRITE_ANSWER_PROMPT_NAME, topic=state["topic"], notes=_format_notes(notes))
    except (*llm.BAD_ANSWER_ERRORS, UserFacingError) as error:
        log.warning("could not write answer for %r: %s", state["topic"], error)

        return {"answer": None}
    note_indexes = {page_notes.index for page_notes in notes}

    code_blocks = [block for page_notes in notes for block in page_notes.code]

    return {"answer": _clean_answer(draft, note_indexes, code_blocks, state.get("related_topics", []))}


def _format_notes(notes: list[PageNotes]) -> str:
    """Writes the page notes as numbered blocks for the prompt.

    Args:
        notes: The notes from all pages.

    Returns:
        One block for each page. Each block starts with the source index. The code numbers continue
        from one page to the next.
    """
    texts: list[str] = []
    first_code_number = 1
    for page_notes in notes:
        texts.append(
            f"[{page_notes.index}] summary: {page_notes.summary}\n"
            f"key_points: {', '.join(page_notes.key_points) or '(none)'}\n"
            f"steps: {', '.join(page_notes.steps) or '(none)'}\n"
            f"pitfalls: {', '.join(page_notes.pitfalls) or '(none)'}\n"
            f"code blocks: {format_code_blocks(page_notes.code, first_code_number)}"
        )
        first_code_number += len(page_notes.code)

    return "\n\n".join(texts)


def _clean_answer(
    draft: Answer, note_indexes: set[int], code_blocks: list[CodeBlock], related_topics: list[str]
) -> Answer | None:
    """Removes incorrect sources from the answer, and adds the selected code and the missing next topics.

    Args:
        draft: The answer of the model.
        note_indexes: The source indexes that exist.
        code_blocks: The code blocks from all notes.
        related_topics: The next topics to use if the model gives none.

    Returns:
        The clean answer. None if the overview has no text or no correct source, or if a guide
        has too few steps.
    """
    overview = Overview(
        text=draft.overview.text.strip(),
        sources=_keep_known_sources(draft.overview.sources, note_indexes),
        code=pick_code_blocks(draft.overview.code_numbers, code_blocks),
    )
    if not overview.text or not overview.sources:
        return None
    steps = _clean_steps(draft.steps, note_indexes, code_blocks) if draft.format == "guide" else []
    if draft.format == "guide" and len(steps) < GUIDE_MIN_STEPS:
        return None

    return Answer(
        format=draft.format,
        overview=overview,
        steps=steps,
        next_topics=clean_texts(draft.next_topics) or clean_texts(related_topics),
    )


def _clean_steps(
    steps: list[GuideStep], note_indexes: set[int], code_blocks: list[CodeBlock]
) -> list[GuideStep]:
    """Keeps the guide steps that have a title, an explanation and a correct source.

    Args:
        steps: The steps from the model.
        note_indexes: The source indexes that exist.
        code_blocks: The code blocks from all notes.

    Returns:
        A maximum of `GUIDE_MAX_STEPS` clean steps.
    """
    cleaned = [
        GuideStep(
            title=step.title.strip(),
            explanation=step.explanation.strip(),
            try_this=step.try_this.strip(),
            sources=_keep_known_sources(step.sources, note_indexes),
            code=pick_code_blocks(step.code_numbers, code_blocks),
        )
        for step in steps
    ]
    complete = [step for step in cleaned if step.title and step.explanation and step.sources]

    return complete[:GUIDE_MAX_STEPS]


def _keep_known_sources(sources: list[int], note_indexes: set[int]) -> list[int]:
    """Removes duplicate source indexes and indexes that do not exist.

    Args:
        sources: The source indexes from the model.
        note_indexes: The source indexes that exist.

    Returns:
        The correct indexes in the same order.
    """
    return [index for index in dict.fromkeys(sources) if index in note_indexes]
