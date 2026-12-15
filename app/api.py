"""HTTP API for the chat UI and the approval queue.

    uvicorn app.api:app --port 8000
"""
from __future__ import annotations

import json
from typing import Literal

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

from app import config, db
from app.agent import make_agent, new_session_id
from app.seed import seed
from app.tools import current_actor, current_session, get_order

app = FastAPI(title="Returns & Refunds Agent", version="1.0")

if not db.get_db_path().exists():
    seed()
db.init_schema()
agent = make_agent()


class ChatIn(BaseModel):
    message: str = Field(min_length=1, max_length=4000)
    session_id: str | None = None


class DecisionIn(BaseModel):
    decision: Literal["approve", "reject"]
    reviewer: str = Field(min_length=1, max_length=100)
    note: str = ""


@app.get("/health")
def health():
    return {"ok": True, "mode": agent.mode, "model": config.MODEL if agent.mode == "claude" else None,
            "policy_version": config.load_policy()["policy_version"]}


@app.post("/chat")
def chat(body: ChatIn):
    sid = body.session_id or new_session_id()
    turn = agent.chat(sid, body.message)
    return {"session_id": sid, "reply": turn.reply, "tool_calls": turn.tool_calls,
            "outcome": turn.outcome, "mode": turn.mode}


@app.get("/orders/{order_id}")
def order(order_id: str):
    s, a = current_session.set("api"), current_actor.set("human")
    try:
        res = get_order(order_id=order_id)
    finally:
        current_session.reset(s)
        current_actor.reset(a)
    if not res.get("ok"):
        raise HTTPException(404, res["message"])
    return res


@app.get("/approvals")
def approvals(status: str = "pending"):
    with db.connect() as conn:
        rows = conn.execute(
            "SELECT a.*, r.reason_code, r.session_id, o.item_name, o.category, o.amount AS order_amount,"
            " o.delivery_date, c.name AS customer_name"
            " FROM approvals a JOIN refunds r ON r.id = a.refund_id JOIN orders o ON o.id = a.order_id"
            " JOIN customers c ON c.id = o.customer_id"
            " WHERE (? = 'all' OR a.status = ?) ORDER BY a.id DESC",
            (status, status),
        ).fetchall()
    return [dict(r) for r in rows]


@app.post("/approvals/{approval_id}/decide")
def decide(approval_id: int, body: DecisionIn):
    with db.connect() as conn:
        row = conn.execute("SELECT * FROM approvals WHERE id = ?", (approval_id,)).fetchone()
        if not row:
            raise HTTPException(404, "No such approval.")
        if row["status"] != "pending":
            raise HTTPException(409, f"Already {row['status']}.")
        new_status = "approved" if body.decision == "approve" else "rejected"
        conn.execute(
            "UPDATE approvals SET status=?, reviewer=?, reviewer_note=?, decided_at=datetime('now') WHERE id=?",
            (new_status, body.reviewer, body.note, approval_id),
        )
        conn.execute("UPDATE refunds SET status=? WHERE id=?",
                     ("issued" if new_status == "approved" else "rejected", row["refund_id"]))
        # log the reviewer's decision next to the agent's tool calls
        conn.execute(
            "INSERT INTO audit_log (session_id, actor, tool, input_json, output_json, ok, duration_ms)"
            " VALUES (?,?,?,?,?,1,0)",
            (f"approval-{approval_id}", "human", "approval_decision",
             json.dumps({"approval_id": approval_id, **body.model_dump()}),
             json.dumps({"status": new_status, "refund_id": row["refund_id"], "amount": row["amount"]})),
        )
    return {"ok": True, "approval_id": approval_id, "status": new_status}


@app.get("/audit")
def audit(session_id: str | None = None, tool: str | None = None, limit: int = 200):
    q = "SELECT * FROM audit_log WHERE 1=1"
    params: list = []
    if session_id:
        q += " AND session_id = ?"
        params.append(session_id)
    if tool:
        q += " AND tool = ?"
        params.append(tool)
    q += " ORDER BY id DESC LIMIT ?"
    params.append(min(limit, 1000))
    with db.connect() as conn:
        return [dict(r) for r in conn.execute(q, params).fetchall()]


@app.get("/stats")
def stats():
    with db.connect() as conn:
        one = lambda sql: conn.execute(sql).fetchone()[0]  # noqa: E731
        return {
            "orders": one("SELECT COUNT(*) FROM orders"),
            "refunds_issued": one("SELECT COUNT(*) FROM refunds WHERE status='issued' AND session_id!='seed'"),
            "refunded_amount": one("SELECT COALESCE(SUM(amount),0) FROM refunds WHERE status='issued'"
                                   " AND remedy='refund' AND session_id!='seed'"),
            "pending_approvals": one("SELECT COUNT(*) FROM approvals WHERE status='pending'"),
            "escalations": one("SELECT COUNT(*) FROM escalations"),
            "tool_calls": one("SELECT COUNT(*) FROM audit_log WHERE actor='agent'"),
        }


@app.post("/admin/reset")
def reset():
    n = seed()
    return {"ok": True, "orders": n}
