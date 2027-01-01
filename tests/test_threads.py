from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from time import sleep
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from langgraph.store.memory import InMemoryStore

from ostra_agent import api
from ostra_agent.config import settings
from ostra_agent.memory import research_namespace
from ostra_agent.models import Answer, FetchedSource, Overview, ResearchRun, Resource
from ostra_agent.threads import delete_thread, get_thread, list_threads, save_run

client = TestClient(api.app)


@pytest.fixture
def store(monkeypatch):
    """Gives the API an empty store.

    Args:
        monkeypatch: The pytest fixture that undoes the change after the test.

    Returns:
        The store.
    """
    empty = InMemoryStore()
    monkeypatch.setattr(api, "research_store", empty)

    return empty


def make_run(topic, minutes=0):
    return ResearchRun(
        id=str(uuid4()),
        topic=topic,
        related_topics=["tokio"],
        resources=[Resource(url="https://a.com", title="A", kind="article", reason="good")],
        fetched_sources=[FetchedSource(index=1, url="https://a.com", title="A", markdown="# A")],
        answer=Answer(format="summary", overview=Overview(text="Short.", sources=[1])),
        created_at=datetime.now(UTC) + timedelta(minutes=minutes),
    )


def test_a_thread_keeps_all_its_searches_and_the_first_title(store):
    first, second = make_run("rust"), make_run("rust async")
    save_run(store, "me", "t1", first)
    save_run(store, "me", "t1", second)

    thread = get_thread(store, "me", "t1")

    assert thread is not None
    assert thread.title == "rust"
    assert thread.runs == [first, second]


def test_the_thread_used_last_is_first(store):
    save_run(store, "me", "t1", make_run("rust"))
    save_run(store, "me", "t2", make_run("go"))
    save_run(store, "me", "t1", make_run("rust async"))

    assert [thread.title for thread in list_threads(store, "me")] == ["rust", "go"]


def test_a_user_does_not_see_or_delete_the_thread_of_another_user(store):
    save_run(store, "me", "t1", make_run("rust"))

    assert list_threads(store, "other") == []
    assert get_thread(store, "other", "t1") is None
    assert not delete_thread(store, "other", "t1")
    assert len(list_threads(store, "me")) == 1


def test_delete_hides_the_thread_but_keeps_its_data(store):
    save_run(store, "me", "t1", make_run("rust"))

    assert delete_thread(store, "me", "t1")
    assert list_threads(store, "me") == []
    assert get_thread(store, "me", "t1") is None
    assert not delete_thread(store, "me", "t1")
    assert len(store.search(research_namespace("me"))) == 1


def test_a_search_that_ends_after_the_delete_does_not_restore_the_thread(store):
    save_run(store, "me", "t1", make_run("rust"))
    delete_thread(store, "me", "t1")
    save_run(store, "me", "t1", make_run("rust async"))

    assert list_threads(store, "me") == []


def test_api_lists_reads_and_deletes_a_thread(store):
    thread_id = str(uuid4())
    save_run(store, settings.user_id, thread_id, make_run("rust"))

    assert [thread["id"] for thread in client.get("/research/threads").json()] == [thread_id]
    thread = client.get(f"/research/threads/{thread_id}").json()
    assert thread["runs"][0]["answer"]["overview"]["text"] == "Short."
    assert thread["runs"][0]["fetched_sources"][0]["markdown"] == "# A"
    assert client.delete(f"/research/threads/{thread_id}").status_code == 204
    assert client.get("/research/threads").json() == []
    assert client.get(f"/research/threads/{thread_id}").status_code == 404
    assert client.delete(f"/research/threads/{thread_id}").status_code == 404


def test_stream_refuses_a_deleted_thread(store):
    response = client.get("/research/stream", params={"topic": "rust", "thread_id": str(uuid4())})

    assert "event: error" in response.text
    assert "thread_not_found" in response.text


def test_a_delete_during_the_save_of_a_search_is_not_lost(store, monkeypatch):
    save_run(store, "me", "t1", make_run("rust"))
    read = InMemoryStore.get
    delays = iter([0.1])

    def slow_first_get(*args):
        item = read(*args)
        sleep(next(delays, 0))

        return item

    monkeypatch.setattr(InMemoryStore, "get", slow_first_get)
    with ThreadPoolExecutor() as pool:
        pool.submit(save_run, store, "me", "t1", make_run("rust async"))
        sleep(0.03)
        pool.submit(delete_thread, store, "me", "t1")

    assert list_threads(store, "me") == []


def test_saves_a_page_with_characters_that_postgres_refuses(store):
    run = make_run("rust\0")
    run.fetched_sources[0].markdown = "a\0b \ud800 \\u0000"
    save_run(store, "me", "t1", run)

    thread = get_thread(store, "me", "t1")
    assert thread is not None
    assert thread.title == "rust"
    assert thread.runs[0].fetched_sources[0].markdown == "ab ? \\u0000"


def test_stream_refuses_a_blank_topic():
    assert client.get("/research/stream", params={"topic": "   "}).status_code == 422
