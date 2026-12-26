import logging
from typing import Any

from ostra_agent import llm
from ostra_agent.config import settings
from ostra_agent.models import RelatedTopics, SearchPlan
from ostra_agent.nodes.state import State
from ostra_agent.nodes.texts import clean_texts
from ostra_agent.prompts import PLAN_PROMPT_NAME, RELATED_TOPICS_PROMPT_NAME

log = logging.getLogger(__name__)

RELATED_TOPICS_TEMPERATURE = 0.8


def expand_topics(state: State) -> dict[str, Any]:
    """Asks the model for topics that are related to the topic of the user.

    If the model gives a bad answer, the run continues without related topics.

    Args:
        state: The graph state. The step reads `topic`.

    Returns:
        The update for `related_topics`.

    Raises:
        UserFacingError: If Langfuse or the gateway fails.
    """
    topic = state["topic"]
    count = settings.num_related_topics
    if count <= 0:
        return {"related_topics": []}
    try:
        answer = llm.ask(
            RelatedTopics,
            RELATED_TOPICS_PROMPT_NAME,
            temperature=RELATED_TOPICS_TEMPERATURE,
            topic=topic,
            k=count,
        )
    except llm.BAD_ANSWER_ERRORS as error:
        log.warning("could not get related topics for %r: %s", topic, error)

        return {"related_topics": []}
    names = dict.fromkeys(clean_texts(answer.topics))
    related = [name for name in names if name.lower() != topic.lower()]

    return {"related_topics": related[:count]}


def plan(state: State) -> dict[str, Any]:
    """Asks the model which web searches to run.

    The plan always contains the topic and each related topic.

    Args:
        state: The graph state. The step reads `topic` and `related_topics`.

    Returns:
        The update for `queries`. Each query occurs one time.

    Raises:
        UserFacingError: If Langfuse or the gateway fails.
    """
    topic = state["topic"]
    count = settings.num_queries
    answer = llm.ask(SearchPlan, PLAN_PROMPT_NAME, topic=topic, k=count)
    written = clean_texts(answer.queries)[:count]

    return {"queries": list(dict.fromkeys([topic, *written, *state.get("related_topics", [])]))}
