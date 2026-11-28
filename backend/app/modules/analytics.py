"""Institutional analytics & matching analytics (admin)."""
from __future__ import annotations

from fastapi import APIRouter
from sqlalchemy import text

from ..core.auth import CurrentUserDep, DbDep, require_roles

router = APIRouter(prefix="/api/analytics", tags=["analytics"])


@router.get("/matching")
def matching_analytics(user: CurrentUserDep, db: DbDep):
    require_roles("SUPER_ADMIN", "INSTITUTION_ADMIN")(user)
    inst = None if user.role == "SUPER_ADMIN" else user.institution_id
    params = {"i": inst} if inst else {}
    inst_clause = "WHERE institution_id = :i" if inst else ""

    rec_stats = db.execute(
        text(
            f"""
            SELECT direction, count(*) AS n,
                   coalesce(avg(score), 0) AS avg_score,
                   count(*) FILTER (WHERE status = 'contacted') AS contacted,
                   count(*) FILTER (WHERE status = 'dismissed') AS dismissed
            FROM recommendations {inst_clause}
            GROUP BY direction
            """
        ),
        params,
    ).fetchall()
    req_stats = db.execute(
        text(
            f"""
            SELECT mode, count(*) AS n FROM student_requests {inst_clause} GROUP BY 1
            """
        ),
        params,
    ).fetchall()
    network_stats = db.execute(
        text(
            f"""
            SELECT count(*) AS networks,
                   coalesce(avg(coverage_pct), 0) AS avg_coverage,
                   coalesce(avg((SELECT count(*) FROM support_network_members m
                                 WHERE m.network_id = n.id)), 0) AS avg_members
            FROM support_networks n {inst_clause.replace('institution_id', 'n.institution_id') if inst else ''}
            """
        ),
        params,
    ).fetchall()
    score_buckets = db.execute(
        text(
            f"""
            SELECT width_bucket(score, 0, 1, 10) AS bucket, count(*)
            FROM recommendations {inst_clause}
            GROUP BY 1 ORDER BY 1
            """
        ),
        params,
    ).fetchall()
    top_explanations = db.execute(
        text(
            f"""
            SELECT r.score, u.full_name, r.signals, r.created_at
            FROM recommendations r JOIN users u ON u.id = r.candidate_id
            {('WHERE r.institution_id = :i' if inst else '')}
            ORDER BY r.score DESC LIMIT 5
            """
        ),
        params,
    ).mappings().all()

    return {
        "by_direction": [
            {"direction": d, "count": int(n), "avg_score": round(float(avg), 3),
             "contacted": int(c), "dismissed": int(x)}
            for d, n, avg, c, x in rec_stats
        ],
        "requests_by_mode": [{"mode": m, "count": int(n)} for m, n in req_stats],
        "networks": {
            "count": int(network_stats[0][0]) if network_stats else 0,
            "avg_coverage_pct": round(float(network_stats[0][1]), 1) if network_stats else 0,
            "avg_members": round(float(network_stats[0][2]), 1) if network_stats else 0,
        },
        "score_distribution": [
            {"bucket": int(b), "count": int(c)} for b, c in score_buckets
        ],
        "top_matches": [
            {"score": round(float(r["score"]), 3), "candidate": r["full_name"],
             "signals": r["signals"],
             "created_at": r["created_at"].isoformat()}
            for r in top_explanations
        ],
        "note": "All figures are computed from real application data.",
    }


@router.get("/outcomes")
def outcome_analytics(user: CurrentUserDep, db: DbDep):
    require_roles("SUPER_ADMIN", "INSTITUTION_ADMIN")(user)
    params = {"i": user.institution_id} if user.role != "SUPER_ADMIN" else {}
    clause = "WHERE institution_id = :i" if user.role != "SUPER_ADMIN" else ""
    rows = db.execute(
        text(
            f"""
            SELECT type,
                   count(*) AS total,
                   count(*) FILTER (WHERE verified) AS verified,
                   coalesce(avg(feedback_rating), 0) AS avg_rating
            FROM outcomes {clause}
            GROUP BY type ORDER BY total DESC
            """
        ),
        params,
    ).fetchall()
    funnel = db.execute(
        text(
            f"""
            SELECT
              (SELECT count(*) FROM student_requests {clause}) AS requests,
              (SELECT count(*) FROM recommendations {clause}) AS recommendations,
              (SELECT count(*) FROM introductions {clause}) AS introductions,
              (SELECT count(*) FROM introductions {clause.replace('institution_id', 'institution_id')} AND status='accepted') AS accepted,
              (SELECT count(*) FROM collaborations {clause}) AS collaborations,
              (SELECT count(*) FROM outcomes {clause} AND verified) AS verified_outcomes
            """
        ),
        params,
    ).first()
    return {
        "by_type": [
            {"type": t, "total": int(tot), "verified": int(v),
             "avg_rating": round(float(r), 2)}
            for t, tot, v, r in rows
        ],
        "funnel": {
            "requests": int(funnel[0]), "recommendations": int(funnel[1]),
            "introductions": int(funnel[2]), "accepted": int(funnel[3]),
            "collaborations": int(funnel[4]), "verified_outcomes": int(funnel[5]),
        },
    }


@router.get("/activity")
def activity(user: CurrentUserDep, db: DbDep):
    require_roles("SUPER_ADMIN", "INSTITUTION_ADMIN")(user)
    params = {"i": user.institution_id} if user.role != "SUPER_ADMIN" else {}
    clause = "WHERE institution_id = :i" if user.role != "SUPER_ADMIN" else ""
    daily = db.execute(
        text(
            f"""
            SELECT day, sum(n) AS events FROM (
              SELECT date_trunc('day', created_at)::date AS day, count(*) AS n
              FROM student_requests {clause}
              GROUP BY 1
              UNION ALL
              SELECT date_trunc('day', created_at)::date, count(*)
              FROM introductions {clause}
              GROUP BY 1
              UNION ALL
              SELECT date_trunc('day', created_at)::date, count(*)
              FROM recommendations {clause}
              GROUP BY 1
            ) t
            GROUP BY day ORDER BY day DESC LIMIT 30
            """
        ),
        params,
    ).fetchall()
    return {"daily": [
        {"day": d.isoformat() if d else None, "events": int(n)} for d, n in daily
    ]}
