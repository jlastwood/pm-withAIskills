"""Shared helpers and table schemas for the Initiating and Planning pages."""
import datetime as dt
import re

import pandas as pd
import streamlit as st

TODAY = dt.date.today().isoformat()

REDACTED = "[REDACTED]"

HML = ["H", "M", "L"]

SH_COLS = ["ID", "Name", "Role / Title", "Organization", "Contact", "Category", "Requirements & Expectations",
           "Power", "Interest", "Influence", "Phase of Most Interest", "Current Engagement", "Classification", "Notes"]

GL_COLS = ["Term", "Category", "Canonical Form", "Definition", "Known Variants / Misspellings", "Notes"]

RK_COLS = ["Title", "Statement", "Type", "Category", "Source", "Probability", "Impact", "Impact on constraints",
           "Response strategy", "Mitigation", "Trigger", "Owner", "Status", "Closed reason"]

COLS = {"sh": SH_COLS, "gl": GL_COLS, "rk": RK_COLS}

LEVELS = ["Very Low", "Low", "Medium", "High", "Very High"]

MATRIX = {
    "Very High": ["Medium", "High", "High", "Critical", "Critical"],
    "High": ["Medium", "Medium", "High", "High", "Critical"],
    "Medium": ["Low", "Medium", "Medium", "High", "High"],
    "Low": ["Low", "Low", "Medium", "Medium", "High"],
    "Very Low": ["Low", "Low", "Low", "Medium", "Medium"],
}

def S(key, default=""):
    v = st.session_state.get(key, default)
    return default if v is None else v

def redact() -> bool:
    return bool(S("s_redact", False))

def cell(v) -> str:
    return str(v if v is not None else "").replace("|", "/").replace("\n", " ").strip()

def author() -> str:
    return S("s_author") or "TBC"

def version_line() -> str:
    return f"*Version 1.0 | {TODAY} | {author()} | Draft*"

def mask(text: str) -> str:
    """Mask currency amounts and rates when redaction is on."""
    if not redact():
        return text
    text = re.sub(r"[£$€]\s?\d[\d,\.]*\s?[kKmM]?(?:/day|/hr|/hour)?", REDACTED, text)
    return re.sub(r"\b\d{1,3}(?:,\d{3})+\b", REDACTED, text)

def to_init(rows, cols) -> pd.DataFrame:
    return pd.DataFrame([{c: (r.get(c) or None) for c in cols} for r in rows], columns=cols)

def set_table(name: str, rows: list):
    st.session_state[name + "_rows"] = rows
    st.session_state[name + "_init"] = to_init(rows, COLS[name])
    st.session_state[name + "_ver"] = S(name + "_ver", 0) + 1

def table(name: str, cfg: dict):
    if name + "_init" not in st.session_state:
        st.session_state[name + "_init"] = pd.DataFrame(columns=COLS[name])
    edited = st.data_editor(st.session_state[name + "_init"], key=f"{name}_ed_{S(name + '_ver', 0)}",
                            num_rows="dynamic", column_config=cfg, width="stretch", hide_index=True)
    st.session_state[name + "_rows"] = edited.fillna("").to_dict("records")

def sel(options):
    return st.column_config.SelectboxColumn(options=options)

def register_rows() -> list[dict]:
    rows = [dict(r) for r in S("sh_rows", []) if str(r.get("Name", "")).strip()]
    for i, r in enumerate(rows, 1):
        r["ID"] = r.get("ID") or f"S-{i:02d}"
    return rows

def risk_rows() -> list[dict]:
    return [r for r in S("rk_rows", []) if str(r.get("Title", "")).strip()]

def glossary_rows() -> list[dict]:
    return [r for r in S("gl_rows", []) if str(r.get("Term", "")).strip()]

def priority(p: str, i: str):
    if p in MATRIX and i in LEVELS:
        score = (LEVELS.index(p) + 1) * (LEVELS.index(i) + 1)
        return score, MATRIX[p][LEVELS.index(i)]
    return None, "Unscored"

KEEP = ("s_", "c_", "p_", "g_")


# ---------- planning tables and shared helpers ----------
PLAN_COLS = {
    "pa": ["Type", "Description", "Owner", "Status"],
    "ep": ["Deliverable", "Description", "Acceptance criteria"],
    "rq": ["Requirement", "Source", "Priority", "Deliverable", "Acceptance / test"],
    "wb": ["WBS ID", "Name", "Description", "Acceptance criteria", "Owner"],
    "es": ["WBS ID", "Activity", "Role", "Tier", "Effort (days)", "Basis / assumptions", "Iteration"],
    "rs": ["Role", "Tier", "Name", "Level", "Allocation %", "Notes"],
    "ra": ["Work package", "Responsible", "Accountable", "Consulted", "Informed"],
    "sc": ["Activity", "Effort (days)", "Resources", "Availability %", "Predecessors"],
    "nl": ["Item", "Monthly cost", "Quantity / users", "Borne by"],
    "qm": ["Metric", "Target", "Measured by", "Frequency"],
    "tl": ["Category", "Tool", "Used for"],
    "cm": ["Audience", "Information", "Method", "Frequency", "Owner", "Channel"],
    "ps": ["Criterion", "Weight %", "Notes"],
}
COLS.update(PLAN_COLS)
KEEP = KEEP + ("pl_",)
CONSTRAINTS = ["Scope", "Time", "Cost", "Quality"]
APPETITES = ["— not set —", "Averse", "Cautious", "Balanced", "Seeking"]


def md_table(cols, rows) -> str:
    if not rows:
        return "_None recorded._"
    head = "| " + " | ".join(cols) + " |\n|" + "---|" * len(cols)
    return head + "\n" + "\n".join("| " + " | ".join(cell(r.get(c, "")) or "—" for c in cols) + " |" for r in rows)


def risk_ranking() -> list:
    r = [S(f"pl_rank_{i}", "") for i in range(1, 5)]
    return r if sorted(r) == sorted(CONSTRAINTS) else []


def risk_setup_note() -> str:
    appetite = S("pl_appetite", APPETITES[0])
    if appetite != APPETITES[0] and risk_ranking():
        return f"*Risk appetite: {appetite}. Constraint ranking: " + " > ".join(risk_ranking()) + ".*"
    return "*Draft — appetite and constraint ranking to be set in planning*"
