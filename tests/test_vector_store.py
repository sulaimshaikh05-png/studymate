import time

from tests.helpers import store_chunks


def test_sessions_are_isolated(make_store):
    alice = make_store("studymate_alice")
    bob = make_store("studymate_bob")

    store_chunks(alice, ["alice notes about cells"])
    store_chunks(bob, ["bob notes about rockets"])

    alice.clear_collection()

    assert alice.is_empty()
    assert bob.count() == 1  # Bob's document survived Alice's clear


def test_chunks_come_back_in_document_order(make_store):
    store = make_store()
    texts = [f"chunk number {i}" for i in range(20)]
    store_chunks(store, texts)

    assert [c["text"] for c in store.get_all_chunks()] == texts


def test_get_context_samples_whole_document(make_store):
    store = make_store()
    texts = [f"section {i} " + "filler " * 40 for i in range(100)]
    store_chunks(store, texts)

    context = store.get_context(max_chars=2000)

    assert context["sampled"] is True
    assert len(context["text"]) <= 2000
    assert context["chunks_total"] == 100
    # samples from the end of the document too, not only the start
    assert "section 99" in context["text"]
    assert "section 0 " in context["text"]


def test_get_context_returns_everything_when_small(make_store):
    store = make_store()
    store_chunks(store, ["one small chunk", "another small chunk"])

    context = store.get_context()

    assert context["sampled"] is False
    assert context["chunks_used"] == 2


def test_search_returns_relevant_chunk_with_metadata(make_store):
    store = make_store()
    store_chunks(
        store,
        [
            "mitochondria produce atp energy in the cell",
            "the french revolution began in 1789",
            "rockets burn fuel to produce thrust",
        ],
    )

    result = store.search("mitochondria atp energy", n_results=2)

    assert "mitochondria" in result["documents"][0]
    assert result["metadatas"][0]["page"] == 1


def test_search_drops_unrelated_chunks(make_store):
    store = make_store()
    store_chunks(store, ["mitochondria produce atp energy"])

    result = store.search("zebra quantum violin", max_distance=0.5)

    assert result["documents"] == []


def test_search_on_empty_store(make_store):
    assert make_store().search("anything")["documents"] == []


def test_mmr_avoids_duplicates(make_store):
    store = make_store()
    store_chunks(
        store,
        [
            "cell energy atp mitochondria",
            "cell energy atp mitochondria",
            "cell energy atp mitochondria",
            "cell energy glucose respiration",
        ],
    )

    result = store.search("cell energy atp", n_results=2, max_distance=1.5)

    assert len(set(result["documents"])) == 2


def test_purge_only_removes_old_collections(make_store):
    old = make_store("studymate_old")
    old.client.delete_collection("studymate_old")
    old.client.create_collection(
        "studymate_old", metadata={"created_at": time.time() - 48 * 3600}
    )

    fresh = make_store("studymate_fresh")
    me = make_store("studymate_me")

    removed = me.purge_stale_collections(max_age_hours=24)

    names = [c if isinstance(c, str) else c.name for c in me.client.list_collections()]

    assert removed == 1
    assert "studymate_old" not in names
    assert "studymate_fresh" in names and "studymate_me" in names
