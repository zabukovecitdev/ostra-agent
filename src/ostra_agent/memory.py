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
    """Gives the place in the store for the research runs of one user.

    Args:
        user_id: The id of the user.

    Returns:
        The namespace for the store.
    """
    return ("users", user_id, "research")


def threads_namespace(user_id: str) -> tuple[str, ...]:
    """Gives the place in the store for the threads of one user.

    Args:
        user_id: The id of the user.

    Returns:
        The namespace for the store.
    """
    return ("users", user_id, "threads")


def open_memory() -> tuple[BaseCheckpointSaver[str], BaseStore]:
    """Opens the checkpointer and the long-term memory.

    Both use Postgres if `DATABASE_URL` is set. If not, they keep the data in memory only.

    Returns:
        The checkpointer and the store.

    Raises:
        UserFacingError: If Postgres is not available.
    """
    if settings.database_url is None:
        return MemorySaver(), InMemoryStore()

    pool: ConnectionPool[Connection[DictRow]] = ConnectionPool(
        settings.database_url.get_secret_value(),
        min_size=1,
        max_size=10,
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
