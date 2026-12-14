from research_agent.topics import RelatedTopics, pick_related_topics


def test_pick_related_topics_asks_for_related_topics(fake_model):
    model = fake_model(RelatedTopics(topics=["Kubernetes", "cgroups"]))

    assert pick_related_topics("Docker", 2) == ["Kubernetes", "cgroups"]
    assert model.schema is RelatedTopics
    assert "Docker" in model.prompt and "exactly 2 topics" in model.prompt
