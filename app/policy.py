"""Deterministic return policy. No LLM is involved in these decisions."""
from __future__ import annotations

from datetime import date

from app.config import load_policy, reference_date


def evaluate(order: dict, reason_code: str, prior_refunds: list[dict]) -> dict:
    """Decide whether an order can be refunded or replaced for this reason.

    `prior_refunds` are refund rows for the order that are issued or pending.
    """
    p = load_policy()
    reasons: list[str] = []
    category = order["category"]
    is_defect = reason_code in p["defect_reasons"]

    if reason_code not in p["reason_codes"]:
        reasons.append(f"Unknown reason code '{reason_code}'.")

    status = order["status"]
    if status == "in_transit":
        reasons.append("Order has not been delivered yet.")
    elif status == "cancelled":
        reasons.append("Order was cancelled, so there is nothing to refund.")
    elif status == "refunded":
        reasons.append("Order has already been refunded.")

    if len(prior_refunds) >= p["max_refunds_per_order"]:
        reasons.append("A refund or replacement already exists for this order.")

    if category in p["non_returnable_categories"]:
        reasons.append(f"Category '{category}' is non-returnable.")

    if order.get("final_sale") and not is_defect:
        reasons.append("Final-sale item: returns are accepted only if it arrived damaged, defective or wrong.")

    days_since_delivery = None
    window = p["return_window_days"].get(category, 0)
    if is_defect:
        window = max(window, p["defect_window_days"])
    if order.get("delivery_date"):
        days_since_delivery = (reference_date() - date.fromisoformat(order["delivery_date"])).days
        if days_since_delivery > window:
            reasons.append(
                f"Return window closed: delivered {days_since_delivery} days ago, window is {window} days."
            )

    eligible = not reasons
    already = sum(r["amount"] for r in prior_refunds if r["remedy"] == "refund")
    max_refund = max(0.0, float(order["amount"]) - already) if eligible else 0.0

    remedies: list[str] = []
    if eligible:
        remedies.append("refund")
        if order.get("in_stock") and is_defect:
            remedies.append("replacement")
        elif order.get("in_stock") and reason_code == "wrong_size":
            remedies.append("replacement")

    return {
        "order_id": order["id"],
        "eligible": eligible,
        "reason_code": reason_code,
        "reasons_not_eligible": reasons,
        "days_since_delivery": days_since_delivery,
        "return_window_days": window,
        "max_refund_amount": max_refund,
        "allowed_remedies": remedies,
        "approval_threshold": p["approval_threshold"],
        "requires_human_approval_if_refunded": eligible and max_refund > p["approval_threshold"],
        "policy_version": p["policy_version"],
    }
