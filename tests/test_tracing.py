from research_agent import tracing


def test_langfuse_client_uses_the_settings(monkeypatch):
    created = {}
    monkeypatch.setattr(tracing, "Langfuse", lambda **kwargs: created.update(kwargs))

    tracing.start_langfuse()

    assert created == {
        "public_key": "pk-lf-test",
        "secret_key": "sk-lf-test",
        "base_url": "http://langfuse.test",
    }


def test_run_config_traces_the_run_as_a_session(monkeypatch):
    monkeypatch.setattr(tracing, "Langfuse", lambda **kwargs: None)
    monkeypatch.setattr(tracing, "CallbackHandler", lambda public_key: f"handler for {public_key}")

    run = tracing.run_config("run-1")

    assert run["callbacks"] == ["handler for pk-lf-test"]
    assert run["run_name"] == "research"
    assert run["metadata"]["langfuse_session_id"] == "run-1"
