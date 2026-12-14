from research_agent.plan import SearchPlan, plan_queries


def test_plan_queries_asks_for_a_search_plan(fake_model):
    model = fake_model(SearchPlan(queries=["a", "b"]))

    assert plan_queries("rust", 2) == ["a", "b"]
    assert model.schema is SearchPlan
    assert "rust" in model.prompt
