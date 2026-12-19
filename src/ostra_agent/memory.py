"""Where the agent keeps its checkpoints and long-term memories.

With `DATABASE_URL` set, both live in Postgres and survive restarts. Without it, both
stay in memory, which is enough for tests and one-off CLI runs.
"""

import atexit
import logging

import psycopg
from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.checkpoint.memory import MemorySaver
from langgraph.checkpoint.postgres import PostgresSaver
from langgraph.store.base import BaseStore
from langgraph.store.memory import InMemoryStore
from langgraph.store.postgres import PostgresStore
from psycopg import Connection
from psycopg.rows import DictRow, dict_row
from psycopg_pool import ConnectionPool

from ostra_agent.config import settings
from ostra_agent.errors import UserFacingError

log = logging.getLogger(__name__)


def research_namespace(user_id: str) -> tuple[str, ...]:
    """Names the store folder that holds one user's past research runs.

    Args:
        user_id: The user the memories belong to.

    Returns:
        The namespace to pass to the store.
    """
    return ("users", user_id, "research")


def open_memory() -> tuple[BaseCheckpointSaver[str], BaseStore]:
    """Builds the checkpointer and the store from the settings.

    With Postgres, both share one connection pool, and the tables are created when missing.

    Returns:
        The checkpointer and the store.

    Raises:
        UserFacingError: When Postgres cannot be reached or set up.
    """
    if settings.database_url is None:
        return MemorySaver(), InMemoryStore()

    pool: ConnectionPool[Connection[DictRow]] = ConnectionPool(
        settings.database_url.get_secret_value(),
        min_size=1,
        max_size=10,
        # The settings the LangGraph Postgres classes expect from a connection.
        kwargs={"autocommit": True, "prepare_threshold": 0, "row_factory": dict_row},
        open=False,
    )
    try:
        pool.open(wait=True, timeout=10)
        checkpointer = PostgresSaver(pool)
        store = PostgresStore(pool)
        checkpointer.setup()
        store.setup()
    except (psycopg.Error, TimeoutError) as error:
        pool.close()
        log.exception("could not open Postgres memory")
        raise UserFacingError("Could not reach Postgres at DATABASE_URL.") from error
    atexit.register(pool.close)
    return checkpointer, store
