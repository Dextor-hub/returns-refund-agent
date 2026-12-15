"""Approval queue for refunds above the threshold."""
import streamlit as st

from api_client import get, post

st.set_page_config(page_title="Returns Agent · Approvals", page_icon="✅", layout="wide")
st.title("✅ Refund approval queue")
st.caption("Refunds above the approval threshold are held here. Nothing is paid out until a reviewer approves.")

reviewer = st.sidebar.text_input("Reviewer name", value="ops.reviewer")
view = st.sidebar.radio("Show", ["pending", "approved", "rejected", "all"])

items = get("/approvals", status=view)
if not items:
    st.info("Nothing here right now. Ask the chat for a refund over ₹5,000 (try ORD-1002).")

for a in items:
    with st.container(border=True):
        left, right = st.columns([3, 1])
        with left:
            st.markdown(f"### ₹{a['amount']:,.0f} · {a['order_id']} · {a['item_name']}")
            st.write(f"**Customer:** {a['customer_name']}  ·  **Category:** {a['category']}  ·  "
                     f"**Order value:** ₹{a['order_amount']:,.0f}  ·  **Delivered:** {a['delivery_date']}")
            st.write(f"**Reason code:** `{a['reason_code']}`  ·  **Chat session:** `{a['session_id']}`")
            st.markdown(f"**Agent's reasoning:** {a['agent_reasoning']}")
            st.caption(f"Requested {a['created_at']} UTC · status **{a['status']}**"
                       + (f" · by {a['reviewer']}: {a['reviewer_note']}" if a.get("reviewer") else ""))
        with right:
            if a["status"] == "pending":
                note = st.text_input("Note", key=f"note-{a['id']}")
                c1, c2 = st.columns(2)
                if c1.button("Approve", key=f"ok-{a['id']}", type="primary", use_container_width=True):
                    post(f"/approvals/{a['id']}/decide", {"decision": "approve", "reviewer": reviewer, "note": note})
                    st.rerun()
                if c2.button("Reject", key=f"no-{a['id']}", use_container_width=True):
                    post(f"/approvals/{a['id']}/decide", {"decision": "reject", "reviewer": reviewer, "note": note})
                    st.rerun()
