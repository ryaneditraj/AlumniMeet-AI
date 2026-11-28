"""Knowledge graph: real edges from graph_edges, entity expansion, search."""
from __future__ import annotations

import json
from typing import Any

from fastapi import APIRouter, Query
from sqlalchemy import text

from ..core.auth import CurrentUserDep, DbDep
from ..core.errors import NotFoundError

router = APIRouter(prefix="/api/graph", tags=["graph"])

ENTITY_TABLES = {
    "STUDENT": ("users", "role = 'STUDENT'"),
    "ALUMNI": ("users", "role = 'ALUMNI'"),
    "USER": ("users", "true"),
    "SKILL": ("skills", "true"),
    "PROJECT": ("projects", "true"),
    "OPPORTUNITY": ("opportunities", "true"),
    "COMPANY": (None, None),          # implicit via metadata
    "INDUSTRY": (None, None),
    "DEPARTMENT": ("departments", "true"),
    "GOAL": (None, None),
    "NEED": (None, None),
}


@router.get("")
def get_graph(
    user: CurrentUserDep,
    db: DbDep,
    rel_types: list[str] = Query(default=[]),
    entity_types: list[str] = Query(default=[]),
    center_id: str | None = None,
    limit: int = Query(default=300, ge=10, le=1000),
    q: str | None = None,
):
    """Return nodes+edges that actually exist in graph_edges (tenant-scoped)."""
    clauses = ["e.institution_id = :i"]
    params: dict[str, Any] = {"i": user.institution_id, "lim": limit}
    if rel_types:
        clauses.append("e.rel_type = ANY(:rels)")
        params["rels"] = rel_types
    if entity_types:
        clauses.append("(e.src_type = ANY(:ets) OR e.dst_type = ANY(:ets))")
        params["ets"] = entity_types
    if center_id:
        clauses.append("(e.src_id = CAST(:c AS uuid) OR e.dst_id = CAST(:c AS uuid))")
        params["c"] = center_id

    edges = db.execute(
        text(
            f"""
            SELECT e.id, e.src_type, e.src_id, e.rel_type, e.dst_type, e.dst_id,
                   e.metadata, e.source, e.verification_status, e.visibility,
                   e.consent_status, e.created_at
            FROM graph_edges e
            WHERE {' AND '.join(clauses)}
              AND e.consent_status <> 'revoked'
            ORDER BY e.created_at DESC
            LIMIT :lim
            """
        ),
        params,
    ).mappings().all()

    # Collect ids per type, then resolve display names in bulk
    ids: dict[str, set[str]] = {}
    for e in edges:
        ids.setdefault(e["src_type"], set()).add(str(e["src_id"]))
        ids.setdefault(e["dst_type"], set()).add(str(e["dst_id"]))

    labels = _resolve_labels(db, ids, user.institution_id)

    nodes: dict[str, dict] = {}
    for etype, idset in ids.items():
        for eid in idset:
            label, sub = labels.get((etype, eid), (eid[:8], ""))
            nodes[eid] = {
                "id": eid, "type": etype, "label": label, "sublabel": sub,
            }

    # Optional search: include matching nodes even if outside edge limit
    if q:
        extra = db.execute(
            text(
                """
                SELECT id::text, 'SKILL' AS type, name FROM skills
                WHERE name ILIKE '%' || :q || '%' AND id::text = ANY(:ids)
                """
            ),
            {"q": q, "ids": list(ids.get("SKILL", [])) or ["00000000-0000-0000-0000-000000000000"]},
        ).fetchall()

    node_list = [n for n in nodes.values() if n["type"] not in entity_types or entity_types]
    edge_list = [
        {
            "id": str(e["id"]),
            "source": str(e["src_id"]),
            "target": str(e["dst_id"]),
            "rel_type": e["rel_type"],
            "metadata": e["metadata"] or {},
            "source_kind": e["source"],
            "verification": e["verification_status"],
            "consent": e["consent_status"],
            "created_at": e["created_at"].isoformat(),
        }
        for e in edges
    ]
    # filter edges whose endpoints got dropped (e.g. type filter)
    valid = {n["id"] for n in node_list}
    edge_list = [e for e in edge_list if e["source"] in valid and e["target"] in valid]

    rel_summary = db.execute(
        text(
            """
            SELECT rel_type, count(*) AS n FROM graph_edges
            WHERE institution_id = :i AND consent_status <> 'revoked'
            GROUP BY 1 ORDER BY 2 DESC
            """
        ),
        {"i": user.institution_id},
    ).fetchall()

    return {
        "nodes": node_list,
        "edges": edge_list,
        "rel_types": [{"rel_type": r, "count": int(n)} for r, n in rel_summary],
        "stats": {
            "nodes": len(node_list),
            "edges": len(edge_list),
        },
    }


@router.get("/entity/{etype}/{eid}")
def entity_detail(etype: str, eid: str, user: CurrentUserDep, db: DbDep):
    """1-hop expansion around one entity."""
    edges = db.execute(
        text(
            """
            SELECT * FROM graph_edges
            WHERE institution_id = :i
              AND ((src_type = :t AND src_id = CAST(:e AS uuid))
                OR (dst_type = :t AND dst_id = CAST(:e AS uuid)))
              AND consent_status <> 'revoked'
            LIMIT 100
            """
        ),
        {"i": user.institution_id, "t": etype, "e": eid},
    ).mappings().all()
    ids: dict[str, set[str]] = {etype: {eid}}
    for e in edges:
        ids.setdefault(e["src_type"], set()).add(str(e["src_id"]))
        ids.setdefault(e["dst_type"], set()).add(str(e["dst_id"]))
    labels = _resolve_labels(db, ids, user.institution_id)
    nodes = [
        {"id": i, "type": t, "label": labels.get((t, i), (i[:8], ""))[0],
         "sublabel": labels.get((t, i), ("", ""))[1]}
        for t, idset in ids.items() for i in idset
    ]
    return {
        "nodes": nodes,
        "edges": [
            {"id": str(e["id"]), "source": str(e["src_id"]), "target": str(e["dst_id"]),
             "rel_type": e["rel_type"], "metadata": e["metadata"] or {},
             "consent": e["consent_status"], "verification": e["verification_status"]}
            for e in edges
        ],
    }


@router.get("/search")
def graph_search(user: CurrentUserDep, db: DbDep, q: str = Query(min_length=1)):
    """Search people/skills/projects/opportunities for graph exploration."""
    like = f"%{q}%"
    people = db.execute(
        text(
            """
            SELECT u.id::text, u.full_name, u.role,
                   COALESCE(ap.current_org, sp.program) AS sub
            FROM users u
            LEFT JOIN alumni_profiles ap ON ap.user_id = u.id
            LEFT JOIN student_profiles sp ON sp.user_id = u.id
            WHERE u.institution_id = :i AND u.status = 'active'
              AND u.visibility <> 'private'
              AND u.full_name ILIKE :like
            LIMIT 15
            """
        ),
        {"i": user.institution_id, "like": like},
    ).mappings().all()
    skills = db.execute(
        text("SELECT id::text, name AS full_name, 'SKILL' AS role, category AS sub "
             "FROM skills WHERE name ILIKE :like LIMIT 15"),
        {"like": like},
    ).mappings().all()
    opps = db.execute(
        text(
            "SELECT id::text, title AS full_name, 'OPPORTUNITY' AS role, type AS sub "
            "FROM opportunities WHERE institution_id = :i AND title ILIKE :like LIMIT 10"
        ),
        {"i": user.institution_id, "like": like},
    ).mappings().all()
    return {
        "results": [
            {"id": r["id"], "label": r["full_name"],
             "type": ("USER" if r["role"] in ("STUDENT", "ALUMNI") else r["role"]),
             "sublabel": r.get("sub") or r["role"]}
            for r in list(people) + list(skills) + list(opps)
        ]
    }


def _resolve_labels(db, ids: dict[str, set[str]], institution_id: str) -> dict[tuple[str, str], tuple[str, str]]:
    labels: dict[tuple[str, str], tuple[str, str]] = {}

    def add(etype: str, rows) -> None:
        for r in rows:
            labels[(etype, str(r[0]))] = (str(r[1]), str(r[2] or ""))

    if ids.get("STUDENT") or ids.get("ALUMNI") or ids.get("USER"):
        people = (ids.get("STUDENT") or set()) | (ids.get("ALUMNI") or set()) | \
                 (ids.get("USER") or set())
        rows = db.execute(
            text(
                """
                SELECT u.id::text, u.full_name,
                       COALESCE(ap.current_org, sp.program,
                                CASE WHEN u.role='ALUMNI' THEN 'Alumni'
                                     ELSE 'Student' END)
                FROM users u
                LEFT JOIN alumni_profiles ap ON ap.user_id = u.id
                LEFT JOIN student_profiles sp ON sp.user_id = u.id
                WHERE u.id::text = ANY(:ids)
                """
            ),
            {"ids": list(people)},
        ).fetchall()
        for etype in ("STUDENT", "ALUMNI", "USER"):
            if ids.get(etype):
                matched = {str(r[0]) for r in rows}
                for r in rows:
                    if str(r[0]) in ids.get(etype, set()):
                        labels[(etype, str(r[0]))] = (str(r[1]), str(r[2] or ""))

    if ids.get("SKILL"):
        rows = db.execute(
            text("SELECT id::text, name, COALESCE(category,'Skill') FROM skills "
                 "WHERE id::text = ANY(:ids)"),
            {"ids": list(ids["SKILL"])},
        ).fetchall()
        add("SKILL", rows)

    if ids.get("OPPORTUNITY"):
        rows = db.execute(
            text("SELECT id::text, title, type FROM opportunities "
                 "WHERE id::text = ANY(:ids)"),
            {"ids": list(ids["OPPORTUNITY"])},
        ).fetchall()
        add("OPPORTUNITY", rows)

    if ids.get("PROJECT"):
        rows = db.execute(
            text("SELECT id::text, title, status FROM projects "
                 "WHERE id::text = ANY(:ids)"),
            {"ids": list(ids["PROJECT"])},
        ).fetchall()
        add("PROJECT", rows)

    if ids.get("DEPARTMENT"):
        rows = db.execute(
            text("SELECT id::text, name, 'Department' FROM departments "
                 "WHERE id::text = ANY(:ids)"),
            {"ids": list(ids["DEPARTMENT"])},
        ).fetchall()
        add("DEPARTMENT", rows)

    # metadata-driven pseudo entities (GOAL, NEED, INDUSTRY, COMPANY, CAN_PROVIDE targets)
    for etype in ("GOAL", "NEED", "INDUSTRY", "COMPANY"):
        if not ids.get(etype):
            continue
        edges = db.execute(
            text(
                """
                SELECT DISTINCT dst_id::text AS id, metadata->>'goal' AS g,
                       metadata->>'name' AS n, metadata->>'capability' AS c
                FROM graph_edges
                WHERE institution_id = :i AND dst_type = :t
                  AND dst_id::text = ANY(:ids)
                UNION
                SELECT DISTINCT src_id::text, metadata->>'goal', metadata->>'name',
                       metadata->>'capability'
                FROM graph_edges
                WHERE institution_id = :i AND src_type = :t
                  AND src_id::text = ANY(:ids)
                """
            ),
            {"i": institution_id, "t": etype, "list": list(ids[etype]),
             "ids": list(ids[etype])},
        ).fetchall()
        for r in edges:
            name = r[1] or r[2] or r[3] or str(r[0])[:8]
            labels[(etype, str(r[0]))] = (str(name), etype.title())

    # ensure every id has a label
    for etype, idset in ids.items():
        for eid in idset:
            if (etype, eid) not in labels:
                labels[(etype, eid)] = (eid[:8], etype.title())
    return labels
