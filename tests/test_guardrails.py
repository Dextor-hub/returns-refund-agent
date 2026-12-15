import json

import pytest

from app import db
from app.seed import seed
from app.tools import check_eligibility, escalate, get_order, issue_refund


@pytest.fixture(autouse=True)
def fresh_db(tmp_path):
    seed(str(tmp_path / "test.db"))
    yield


def refund(order_id, amount, reason="defective", remedy="refund"):
    return issue_refund(order_id=order_id, amount=amount, remedy=remedy, reason_code=reason, justification="test")


def test_small_eligible_refund_is_issued():
    assert refund("ORD-1001", 899, reason="wrong_size")["status"] == "issued"


def test_refund_above_threshold_waits_for_human():
    res = refund("ORD-1002", 12499)
    assert res["status"] == "pending_approval" and res["approval_id"]


def test_threshold_is_exclusive():
    assert refund("ORD-1017", 5000)["status"] == "issued"
    assert refund("ORD-1018", 5001)["status"] == "pending_approval"


def test_cannot_refund_more_than_paid():
    assert refund("ORD-1001", 50000, reason="wrong_size")["error"] == "AMOUNT_EXCEEDS_LIMIT"


def test_ineligible_order_is_blocked_even_if_model_skips_check():
    assert refund("ORD-1003", 64999, reason="changed_mind")["error"] == "POLICY_VIOLATION"


def test_one_refund_per_order_blocks_splitting():
    assert refund("ORD-1002", 4999)["status"] == "issued"
    assert refund("ORD-1002", 4999)["error"] == "POLICY_VIOLATION"


def test_final_sale_only_for_defects():
    assert check_eligibility(order_id="ORD-1004", reason_code="changed_mind")["eligible"] is False
    assert check_eligibility(order_id="ORD-1005", reason_code="damaged")["eligible"] is True


def test_replacement_needs_stock():
    assert refund("ORD-1012", 0, remedy="replacement")["status"] == "issued"
    assert refund("ORD-1013", 0, remedy="replacement")["error"] == "REMEDY_NOT_ALLOWED"


def test_bad_order_ids_are_rejected_safely():
    assert get_order(order_id="ORD-1001'; DROP TABLE orders;--")["error"] == "INVALID_ORDER_ID"
    assert get_order(order_id="ORD-9999")["error"] == "ORDER_NOT_FOUND"


def test_every_tool_call_is_audited():
    get_order(order_id="ORD-1001")
    check_eligibility(order_id="ORD-1001", reason_code="wrong_size")
    refund("ORD-1003", 1, reason="changed_mind")
    escalate(order_id="ORD-1010", reason="lost_package", summary="test")
    with db.connect() as conn:
        rows = conn.execute("SELECT tool, ok, input_json FROM audit_log ORDER BY id").fetchall()
    assert [r["tool"] for r in rows] == ["get_order", "check_eligibility", "issue_refund", "escalate"]
    assert rows[2]["ok"] == 0
    assert json.loads(rows[2]["input_json"])["order_id"] == "ORD-1003"
