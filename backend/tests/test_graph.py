"""Graph endpoint + networks list: regression tests for psycopg parameter
typing bugs (AmbiguousParameter on `:uid IS NULL`, SyntaxError on
`:ids::uuid[]`) that broke both routes with data present."""
from __future__ import annotations

from .conftest import auth


def test_graph_returns_nodes_and_edges(client, student):
    r = client.get("/api/graph?limit=50", headers=auth(student))
    assert r.status_code == 200, r.text
    body = r.json()
    assert isinstance(body["nodes"], list)
    assert isinstance(body["edges"], list)
    assert "rel_types" in body
    # entity endpoint (same param patterns) must work too
    if body["nodes"]:
        n = body["nodes"][0]
        r = client.get(f"/api/graph/entity/{n['type']}/{n['id']}",
                       headers=auth(student))
        assert r.status_code == 200, r.text
    # search route
    r = client.get("/api/graph/search?q=python", headers=auth(student))
    assert r.status_code == 200, r.text


def test_networks_list_after_create(client, student):
    """GET /api/matching/networks must not 500 (param `:uid IS NULL` bug)."""
    r = client.post("/api/matching/network", headers=auth(student),
                    json={"text": "I need mentorship and career advice"})
    assert r.status_code == 200, r.text
    r = client.get("/api/matching/networks", headers=auth(student))
    assert r.status_code == 200, r.text
    nets = r.json()["networks"]
    assert nets, "created network must appear in the list"
    assert nets[0]["members"] is not None
