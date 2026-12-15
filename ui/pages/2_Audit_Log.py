"""Audit log of every tool call and human decision."""
import json

import pandas as pd
import streamlit as st

from api_client import get

st.set_page_config(page_title="Returns Agent · Audit log", page_icon="📜", layout="wide")
st.title("📜 Audit log")
st.caption("Every tool call the agent makes and every human approval decision, with inputs, outputs and timing.")

c1, c2, c3 = st.columns(3)
session = c1.text_input("Session id", value=st.session_state.get("session_id", ""))
tool = c2.selectbox("Tool", ["", "get_order", "check_eligibility", "issue_refund", "escalate", "approval_decision"])
limit = c3.number_input("Rows", 10, 1000, 200, step=50)

rows = get("/audit", **{k: v for k, v in {"session_id": session or None, "tool": tool or None,
                                          "limit": int(limit)}.items() if v})
if not rows:
    st.info("No entries yet.")
    st.stop()

df = pd.DataFrame(rows)
df["ok"] = df["ok"].map({1: "✅", 0: "⛔"})
st.dataframe(df[["id", "ts", "session_id", "actor", "tool", "ok", "duration_ms", "input_json", "output_json"]],
             use_container_width=True, hide_index=True)

blocked = df[df["ok"] == "⛔"]
st.metric("Blocked or failed calls", len(blocked))

pick = st.selectbox("Inspect entry", df["id"].tolist())
row = df[df["id"] == pick].iloc[0]
a, b = st.columns(2)
a.markdown("**Input**")
a.json(json.loads(row["input_json"]))
b.markdown("**Output**")
b.json(json.loads(row["output_json"]))
