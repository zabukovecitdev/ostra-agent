from datetime import UTC, datetime
from threading import Lock
from typing import Any

from langgraph.store.base import BaseStore, Item

from ostra_agent.memory import research_namespace, threads_namespace
from ostra_agent.models import ResearchRun, Thread, ThreadSummary

MAX_THREADS = 100
MAX_RUNS = 100

_thread_change = Lock()


def list_threads(store: BaseStore, user_id: str) -> list[ThreadSummary]:
    """Lists the threads of one user that are not deleted.

    Args:
        store: The long-term memory.
        user_id: The id of the user.

    Returns:
        A maximum of `MAX_THREADS` threads. The thread that was used last is first.
    """
    items = store.search(threads_namespace(user_id), filter={"deleted_at": None}, limit=MAX_THREADS)
    items.sort(key=lambda item: item.updated_at, reverse=True)

    return [
        ThreadSummary(id=item.key, title=item.value["title"], updated_at=item.updated_at) for item in items
    ]


def get_thread(store: BaseStore, user_id: str, thread_id: str) -> Thread | None:
    """Reads one thread with its searches.

    Args:
        store: The long-term memory.
        user_id: The id of the user.
        thread_id: The id of the thread.

    Returns:
        The thread, with the oldest search first. None if it does not exist or is deleted.
    """
    item = _find_thread(store, user_id, thread_id)
    if item is None:
        return None
    runs = store.search(research_namespace(user_id), filter={"thread_id": thread_id}, limit=MAX_RUNS)
    runs.sort(key=lambda run: run.created_at)

    return Thread(
        id=thread_id,
        title=item.value["title"],
        runs=[ResearchRun.model_validate(run.value) for run in runs],
    )


def thread_exists(store: BaseStore, user_id: str, thread_id: str) -> bool:
    """Tells if the user can use a thread.

    Args:
        store: The long-term memory.
        user_id: The id of the user.
        thread_id: The id of the thread.

    Returns:
        True if the thread exists and is not deleted.
    """
    return _find_thread(store, user_id, thread_id) is not None


def save_run(store: BaseStore, user_id: str, thread_id: str, run: ResearchRun) -> None:
    """Saves a completed search in its thread. The first search makes the thread and gives it a title.

    If the user deleted the thread during the search, the thread stays deleted.

    Args:
        store: The long-term memory.
        user_id: The id of the user.
        thread_id: The id of the thread.
        run: The completed search.
    """
    value = _storable(run.model_dump(mode="json"))
    store.put(research_namespace(user_id), run.id, {**value, "thread_id": thread_id})
    with _thread_change:
        saved = store.get(threads_namespace(user_id), thread_id)
        thread = saved.value if saved else {"title": value["topic"], "deleted_at": None}
        store.put(threads_namespace(user_id), thread_id, thread)


def delete_thread(store: BaseStore, user_id: str, thread_id: str) -> bool:
    """Hides a thread from the user. The thread and its searches stay in the store.

    Args:
        store: The long-term memory.
        user_id: The id of the user.
        thread_id: The id of the thread.

    Returns:
        False if the thread does not exist or is already deleted.
    """
    with _thread_change:
        item = _find_thread(store, user_id, thread_id)
        if item is None:
            return False
        deleted = {**item.value, "deleted_at": datetime.now(UTC).isoformat()}
        store.put(threads_namespace(user_id), thread_id, deleted)

    return True


def _find_thread(store: BaseStore, user_id: str, thread_id: str) -> Item | None:
    """Finds a thread that the user can see.

    Args:
        store: The long-term memory.
        user_id: The id of the user.
        thread_id: The id of the thread.

    Returns:
        The saved thread. None if it does not exist or is deleted.
    """
    item = store.get(threads_namespace(user_id), thread_id)
    if item is None or item.value["deleted_at"] is not None:
        return None

    return item


def _storable(value: Any) -> Any:
    """Removes the characters that Postgres cannot keep in JSON. A web page can contain them.

    Args:
        value: A JSON value.

    Returns:
        The same value, without NUL characters and with `?` for each broken Unicode character.
    """
    if isinstance(value, str):
        return value.replace("\0", "").encode("utf-8", "replace").decode("utf-8")
    if isinstance(value, list):
        return [_storable(item) for item in value]
    if isinstance(value, dict):
        return {key: _storable(item) for key, item in value.items()}

    return value
