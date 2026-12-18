"""Guided Initiating wizard (pm-initiating) - clean forms, no AI required.

Run:  streamlit run app.py
Steps: Charter, Stakeholders, Profile, draft Risk Register - plus the living Project Glossary.
Optional AI, in this order: the user's own Claude Code CLI when run locally with
PM_LOCAL_CLAUDE=1; else their OWN Anthropic API key from the sidebar; else copy a prompt
into claude.ai and paste the reply back, where it is parsed into the fields.
Nothing is stored on the server: users download a ZIP of Markdown deliverables and a
project.json they can re-upload later to resume.
"""
import datetime as dt
import io
import json
import re
import zipfile

import pandas as pd
import streamlit as st

from common import *  # shared helpers and table schemas
import ai_bridge
import planning

MODEL = "claude-sonnet-5-5"
FOLDERS = ["01-Initiating", "02-Planning", "03-Executing", "04-Monitoring", "05-Closing", "_process"]
BUDGET_NOTE = ("Financial details are masked in this version. Contract values, rates, day counts, and the "
               "payment schedule are held in the signed contract and SOW and are available to authorised "
               "parties on request.")

CHARTER = [
    ("purpose", "1. Project Purpose / Justification", "The business need this project meets."),
    ("objectives", "2. Measurable Objectives & Success Criteria", "One per line. Tie each to a metric."),
    ("requirements", "3. High-Level Requirements", "One per line."),
    ("description", "4. High-Level Project Description & Boundaries", "What is in scope, and what is explicitly out."),
    ("risks", "5. High-Level Risks", "One per line, with a likely impact."),
    ("milestones", "6. Summary Milestone Schedule", "Milestone - target date, one per line."),
    ("budget", "7. Summary Budget", "Contract value, rates, payment schedule. Masked automatically if redaction is on."),
    ("approval", "8. Approval / Acceptance Requirements", "What 'done' and 'successful' mean, and who accepts."),
    ("pm", "9. Assigned Project Manager & Authority Level", "Name, and what they can approve or spend."),
    ("stake", "10. Key Stakeholders", "Leave blank to fill from the Stakeholder tab."),
    ("sponsor", "11. Sponsor Authorization & Sign-off", "Sponsor name(s) and sign-off date."),
]
GL_CATS = ["Person", "Company", "Acronym", "System", "Jargon"]
# Probability x Impact -> priority (from pm-riskmanagement)
ACRONYM_SKIP = {"TBC", "THE", "AND", "FOR", "NOT", "ALL", "YES", "NO", "N/A", "TBD"}
APPROACH_DEF = {
    "Waterfall": "A delivery approach with stable, fixed scope delivered in sequential phases",
    "Agile": "A delivery approach where scope evolves and work is delivered iteratively",
    "Hybrid": "A delivery approach with a fixed core and iterative delivery elements",
}
LANGS = ["— not yet chosen —", "American English", "British English", "Canadian English"]
LANG_RULES = {"American English": "US spelling; dates as Month D, YYYY",
              "British English": "UK spelling; dates as D Month YYYY",
              "Canadian English": "Canadian spelling; dates as YYYY-MM-DD"}














# ---------- editable tables ----------
















# ---------- deliverable builders ----------
def charter_md() -> str:
    out = [f"# Project Charter — {S('s_name') or '<Project Name>'}\n"]
    for key, title, _ in CHARTER:
        body = S("c_" + key).strip()
        if key == "budget" and redact():
            body = (f"| Item | Amount |\n|------|--------|\n| Contract total | {REDACTED} |\n"
                    f"| Rates / day counts | {REDACTED} |\n| Payment schedule | {REDACTED} |\n\n*{BUDGET_NOTE}*")
        if key == "stake" and not body:
            body = "\n".join(f"- {r['Name']} — {r.get('Role / Title', '')}" for r in register_rows())
        out.append(f"## {title}\n{body or '_TBC_'}\n")
    out.append(version_line())
    return mask("\n".join(out)) if redact() else "\n".join(out)


def register_md() -> str:
    head = "| " + " | ".join(SH_COLS) + " |\n|" + "---|" * len(SH_COLS)
    lines = ["| " + " | ".join(cell(r.get(c, "")) for c in SH_COLS) + " |" for r in register_rows()]
    return f"# Stakeholder Register — {S('s_name')}\n\n{head}\n" + "\n".join(lines) + f"\n\n{version_line()}"


def matrix_md() -> str:
    quad = {"Manage Closely": [], "Keep Satisfied": [], "Keep Informed": [], "Monitor": []}
    for r in register_rows():
        hp, hi = r.get("Power") == "H", r.get("Interest") == "H"
        q = "Manage Closely" if hp and hi else "Keep Satisfied" if hp else "Keep Informed" if hi else "Monitor"
        quad[q].append(r["ID"])
    rows = [("Manage Closely", "High", "High", "Partner / engage actively"),
            ("Keep Satisfied", "High", "Low", "Keep satisfied"),
            ("Keep Informed", "Low", "High", "Keep informed"),
            ("Monitor", "Low", "Low", "Monitor (minimal effort)")]
    body = "\n".join(f"| {q} | {p} | {i} | {s} | {', '.join(quad[q])} |" for q, p, i, s in rows)
    return (f"# Stakeholder Analysis Matrix — {S('s_name')}\n\n"
            "| Quadrant | Power | Interest | Strategy | Stakeholders (IDs) |\n|---|---|---|---|---|\n"
            f"{body}\n\n*High = rated H. M and L count as Low.*\n\n{version_line()}")


def contract_detail() -> str:
    if S("p_contracts", "No") != "Yes":
        return ""
    detail = mask(S("p_contract_notes").strip())
    return f"\n- Contract status: {S('p_contract_status', 'Draft')}" + (f"\n- Contracts: {detail}" if detail else "")


def profile_md() -> str:
    g = S
    return f"""# Project Profile — {g('s_name')}

## Project Header
- Project Name: {g('s_name')}
- Short Name / ID: {g('s_short')}
- Planned Start Date: {g('s_start')}
- Planned End Date: {g('s_end')}
- Reporting Cadence: {g('s_cadence', 'Monthly')}
- Currency: {g('s_currency')}
- Sponsor Documents Folder: {g('s_sponsor_dir')}
- Team Documents Folder: {g('s_team_dir')}
- Country: {g('s_country')}
- Time zone: {g('s_tz')}

## Delivery Approach
- Approach: **{g('p_approach', 'Hybrid')}**
- Rationale: {g('p_rationale')}

## Program Context
- Part of a program? {g('p_program', 'No')} — {g('p_program_name')}
- Project stage: {g('p_stage', 'Idea')}
- Requirements complete? {g('p_req', 'No')}
- Design complete? {g('p_design', 'No')}
- Architecture complete? {g('p_arch', 'No')}
- Dependencies on other projects / workstreams: {g('p_deps')}

## Project Management
- Business PM: {g('p_bpm')}
- Internal / Delivery PM: {g('p_dpm')}

## Resourcing
- Resources assigned? {g('p_resourced', 'No')}
- Known roles / names: {g('p_roles')}

## Contracts
- Contracts in place (draft or signed)? {g('p_contracts', 'No')}{contract_detail()}

## Precedent
- Done this type of project before? {g('p_precedent', 'No')}
- Prior projects / reusable assets / lessons learned: {g('p_prior')}

{version_line()}
"""


def risk_md() -> str:
    rows = risk_rows()
    summary, entries = [], []
    for n, r in enumerate(rows, 1):
        rid = f"R-{n:03d}"
        p, i = r.get("Probability") or "", r.get("Impact") or ""
        score, prio = priority(p, i)
        status = r.get("Status") or "Proposed"
        closed = f"{TODAY} — {r.get('Closed reason') or 'rejected'}" if status == "Closed" else "—"
        summary.append(f"| {rid} | {cell(r['Title'])} | {prio} | {status} | {cell(r.get('Owner')) or 'TBC'} |")
        entries.append(f"""### {rid}: {cell(r['Title'])}

* **Statement:** {cell(r.get('Statement')) or cell(r['Title'])}
* **Type:** {r.get('Type') or 'Threat'}
* **Category:** {r.get('Category') or 'TBC'}
* **Source:** {cell(r.get('Source')) or 'MISSING — a source is required'}
* **Probability:** {p or 'TBC'}
* **Probability trend:** — (first draft)
* **Impact:** {i or 'TBC'}
* **Impact on constraints:** {r.get('Impact on constraints') or 'TBC'}
* **Score / Priority:** {f'{score} → {prio}' if score else 'Unscored'}
* **Response strategy:** {r.get('Response strategy') or 'TBC'}
* **Mitigation:** {cell(r.get('Mitigation')) or 'TBC'} · **Trigger:** {cell(r.get('Trigger')) or 'TBC'}
* **Response approved:** No
* **Added to plan?:** No
* **Owner:** {cell(r.get('Owner')) or 'TBC'}
* **Status:** {status}
* **Raised:** {TODAY} | **Last reviewed:** {TODAY} | **Closed:** {closed}
""")
    head = (f"# Risk Register — {S('s_name')}\n\n"
            f"{risk_setup_note()}\n\n"
            "| ID | Risk | Priority | Status | Owner |\n|---|---|---|---|---|\n")
    body = head + "\n".join(summary) + "\n\n" + "\n".join(entries) + f"\n{version_line()}\n"
    return mask(body)


def open_glossary_items() -> list[str]:
    items = [f"{r['Term']}: definition to confirm" for r in glossary_rows()
             if not str(r.get("Definition", "")).strip() or "(to confirm)" in str(r.get("Definition", ""))]
    items += [l.strip("- ").strip() for l in S("g_open").splitlines() if l.strip()]
    return items


def glossary_md() -> str:
    lang = S("g_lang", LANGS[0])
    if lang == LANGS[0]:
        lang_line = "TBC *(to confirm)*"
    else:
        lang_line = f"{lang} — {S('g_rules') or LANG_RULES[lang]}"
    head = ("| Term | Category (Person/Company/Acronym/System/Jargon) | Canonical Form | Definition | "
            "Known Variants / Misspellings | Notes |\n|---|---|---|---|---|---|")
    lines = ["| " + " | ".join(cell(r.get(c, "")) or "—" for c in GL_COLS) + " |" for r in glossary_rows()]
    items = "\n".join(f"- {i}" for i in open_glossary_items()) or "- None"
    return (f"# Project Glossary — {S('s_name')}\n\n**Language standard:** {lang_line}\n"
            "**Exceptions:** vendor product and field names as the vendor spells them; verbatim quotations left as spoken.\n\n"
            f"{head}\n" + "\n".join(lines) + f"\n\n## Open items requiring verification\n{items}\n\n"
            "## Document Revisions\n| Version | Date | Author | Change |\n|---|---|---|---|\n"
            f"| 0.1 | {TODAY} | {author()} | Glossary created during initiating |\n")


def completeness() -> dict:
    charter_filled = sum(1 for k, _, _ in CHARTER if k != "stake" and S("c_" + k).strip())
    risks = risk_rows()
    return {"charter": charter_filled >= 6, "stakeholders": len(register_rows()) > 0,
            "profile": bool(S("p_rationale").strip() or S("p_bpm").strip() or S("p_dpm").strip()),
            "risks": bool(risks) and all(str(r.get("Source", "")).strip() for r in risks),
            "glossary": bool(glossary_rows()) and S("g_lang", LANGS[0]) != LANGS[0]}


def run_log_md() -> str:
    done = completeness()
    now = dt.datetime.now().strftime("%Y-%m-%d %H:%M")
    steps = [("1", "Develop Project Charter", done["charter"], "01-Initiating/Project-Charter.md"),
             ("2", "Identify Stakeholders", done["stakeholders"], "01-Initiating/Stakeholder-Register.md"),
             ("3", "Analyse & Profile the Project", done["profile"], "01-Initiating/Project-Profile.md"),
             ("4", "Draft the Risk Register", done["risks"], "04-Monitoring/Risk-Register.md")]
    rows = "\n".join(f"| {n} | {t} | {'Done' if d else 'Pending'} | {o if d else ''} | {now if d else ''} |"
                     for n, t, d, o in steps)
    gl = "created" if done["glossary"] else "incomplete (language standard or terms missing)"
    return (f"# pm-initiating run log — {S('s_name')}\n\n| Step | Process | Status | Output | Timestamp |\n"
            f"|---|---|---|---|---|\n{rows}\n\nProject Glossary: {gl} (03-Executing/Project-Glossary.md).\n"
            f"Run mode: guided web wizard. Redaction: {'on' if redact() else 'off'}.\n")


def deliverables() -> dict:
    return {"01-Initiating/Project-Charter.md": charter_md(),
            "01-Initiating/Stakeholder-Register.md": register_md(),
            "01-Initiating/Stakeholder-Analysis-Matrix.md": matrix_md(),
            "01-Initiating/Project-Profile.md": profile_md(),
            "03-Executing/Project-Glossary.md": glossary_md(),
            "04-Monitoring/Risk-Register.md": risk_md(),
            "_process/pm-initiating-run-log.md": run_log_md(),
            **planning.planning_docs()}


def build_zip() -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for f in FOLDERS:
            z.writestr(f + "/", "")
        for extra in (S("s_sponsor_dir"), S("s_team_dir")):
            if extra.strip():
                z.writestr(extra.strip().strip("/") + "/", "")
        for path, text in deliverables().items():
            z.writestr(path, text)
        z.writestr("project.json", snapshot())  # re-upload in the sidebar to resume
    return buf.getvalue()


# ---------- table helpers (callbacks) ----------
def blank_risk(title: str, source: str, category: str = "", statement: str = "") -> dict:
    row = {c: "" for c in RK_COLS}
    row.update(Title=title, Statement=statement or title, Source=source, Category=category,
               Type="Threat", Status="Proposed")
    return row


def import_charter_risks():
    rows = list(S("rk_rows", []))
    have = {str(r.get("Title", "")).lower() for r in rows}
    for line in S("c_risks").splitlines():
        line = line.strip(" -*•\t")
        if line and line.lower() not in have:
            rows.append(blank_risk(line, f"Project Charter §5 ({TODAY})"))
            have.add(line.lower())
    set_table("rk", rows)


def add_pasted_risks():
    """Pasted lines: Title | Category | Statement"""
    rows = list(S("rk_rows", []))
    have = {str(r.get("Title", "")).lower() for r in rows}
    text = S("r_paste")
    for line in (ai_bridge.risk_lines(text) or text).splitlines():
        parts = [p.strip(" -*•\t") for p in line.split("|")]
        if parts and parts[0] and parts[0].lower() not in have:
            cat = parts[1] if len(parts) > 1 else ""
            rows.append(blank_risk(parts[0], f"AI suggestion, to review ({TODAY})", cat if cat else "",
                                   parts[2] if len(parts) > 2 else ""))
            have.add(parts[0].lower())
    set_table("rk", rows)
    st.session_state["r_paste"] = ""


def prefill_glossary():
    rows = list(S("gl_rows", []))
    have = {str(r.get("Term", "")).lower() for r in rows}

    def add(term, cat, canon, defn, notes=""):
        if term and term.lower() not in have:
            rows.append({"Term": term, "Category": cat, "Canonical Form": canon, "Definition": defn,
                         "Known Variants / Misspellings": "", "Notes": notes})
            have.add(term.lower())

    if S("s_short"):
        add(S("s_short"), "Jargon", S("s_name"), "Short name used for the project in file names and reports")
    for r in register_rows():
        parts = r["Name"].split()
        short = f"{parts[0]} {parts[-1][0]}." if len(parts) > 1 else parts[0]
        org = str(r.get("Organization", "")).strip()
        role = str(r.get("Role / Title", "")).strip() or "Project stakeholder"
        add(short, "Person", r["Name"], role + (f", {org}" if org else ""), "From Stakeholder Register")
        add(org, "Company", org, "Organization involved in the project (to confirm)", "From Stakeholder Register")
    approach = S("p_approach", "Hybrid")
    add(approach, "Jargon", approach, APPROACH_DEF[approach], "From Project Profile")
    for r in planning.R("rs", "Role"):
        add(r["Role"], "Jargon", r["Role"], "Project role (to confirm)", "From Resource plan")
    for r in planning.R("tl", "Tool"):
        add(r["Tool"], "System", r["Tool"], f"Tool used for {r.get('Used for') or 'the project'} (to confirm)", "From Tools & Technology")
    text = " ".join(S(k) for k in ["c_purpose", "c_objectives", "c_requirements", "c_description", "p_rationale"])
    for tok in sorted(set(re.findall(r"\b[A-Z]{2,6}\b", text))):
        if tok not in ACRONYM_SKIP:
            add(tok, "Acronym", "", "(to confirm)", "Found in charter or profile text")
    set_table("gl", rows)


# ---------- AI helpers (optional) ----------
def context() -> str:
    return (f"Project: {S('s_name')}. Dates: {S('s_start')} to {S('s_end')}. Country: {S('s_country')}. "
            f"Prepared by: {author()}.")


def section_prompt(key: str, title: str) -> str:
    if key == "budget" and redact():
        return ""
    return (f"I'm writing the '{title}' section of a project charter.\n{context()}\n"
            f"My notes so far:\n{S('c_' + key).strip() or '(none yet)'}\n\n"
            "Draft only this section in concise Markdown. Mark anything you don't know as TBC. "
            "Do not invent names, dates or figures.")


def risk_prompt() -> str:
    return (f"Act as a project risk analyst. {context()}\n"
            f"Objectives and success criteria:\n{S('c_objectives') or '(none)'}\n"
            f"Scope and boundaries:\n{S('c_description') or '(none)'}\n"
            f"Delivery approach: {S('p_approach', 'Hybrid')}. Stakeholders: "
            f"{', '.join(r['Name'] for r in register_rows()) or '(none)'}.\n\n"
            "Review the project top down and suggest up to 8 HIGH-LEVEL risks. Output one risk per line "
            "in exactly this format: Title | Category | Because <cause>, <risk> may occur, leading to <effect>.\n"
            "Categories: Scope, Schedule, Cost, Quality, Resource, Procurement, Technical, External, "
            "Stakeholder, Governance. Do not include figures.")


def ai_ready() -> str:
    """'local', 'api' or '' (copy and paste)."""
    if ai_bridge.local_claude():
        return "local"
    return "api" if S("api_key") else ""


def ai_call(prompt: str) -> str:
    prompt = mask(prompt)
    if ai_ready() == "local":
        return ai_bridge.run_claude(prompt)
    import anthropic
    client = anthropic.Anthropic(api_key=S("api_key"))
    r = client.messages.create(model=MODEL, max_tokens=4000, system=ai_bridge.SYSTEM,
                               messages=[{"role": "user", "content": prompt}])
    return r.content[0].text


def empty_sections() -> list:
    return [(k, t) for k, t, _ in CHARTER
            if not S("c_" + k).strip() and not (k == "budget" and redact())]


def charter_prompt() -> str:
    notes = "\n\n".join(f"{t}:\n{S('c_' + k).strip()}" for k, t, _ in CHARTER
                        if S("c_" + k).strip() and not (k == "budget" and redact()))
    wanted = "\n".join(f'- "{k}": {t}' for k, t in empty_sections())
    return mask(f"Draft the missing sections of a project charter.\n{context()}\n\n"
                f"What is already written:\n{notes or '(nothing yet)'}\n\n"
                f"Return ONLY a JSON object with these keys, each a concise Markdown string:\n{wanted}\n\n"
                "Mark anything you don't know as TBC. Do not invent names, dates or figures.")


def apply_sections(reply: str):
    """Fill empty charter sections only, so typed text is never overwritten."""
    found = ai_bridge.parse_sections(reply, [k for k, _ in empty_sections()])
    for k, v in found.items():
        st.session_state["c_" + k] = v
    st.session_state["ai_note"] = f"Filled {len(found)} empty section(s). Review them before use."


def run_ai(job):
    st.session_state["ai_err"] = st.session_state["ai_note"] = ""
    try:
        job()
    except Exception as e:  # show the problem, never crash the page
        st.session_state["ai_err"] = f"AI draft failed: {e}"


def ai_draft(key: str, title: str):
    def job():
        st.session_state["c_" + key] = ai_call(section_prompt(key, title))
    run_ai(job)


def ai_draft_all():
    run_ai(lambda: apply_sections(ai_call(charter_prompt())))


def paste_charter():
    def job():
        apply_sections(S("c_paste_all"))
        st.session_state["c_paste_all"] = ""
    run_ai(job)


def ai_risks():
    def job():
        lines = ai_bridge.risk_lines(ai_call(risk_prompt()))
        if not lines:
            raise ValueError("Claude returned no lines in the 'Title | Category | Statement' form.")
        st.session_state["r_paste"] = lines
        add_pasted_risks()
        st.session_state["ai_note"] = f"Added {len(lines.splitlines())} suggestion(s) as Proposed risks."
    run_ai(job)


# ---------- save / load ----------


def snapshot() -> str:
    data = {k: v for k, v in st.session_state.items() if k.startswith(KEEP) and isinstance(v, (str, bool, int, float))}
    for name in COLS:
        data[name + "_rows"] = S(name + "_rows", [])
    return json.dumps(data, indent=2)


def load_snapshot(upload):
    data = json.loads(upload.getvalue())
    for k, v in data.items():
        if k.startswith(KEEP):
            st.session_state[k] = v
    for name in COLS:
        set_table(name, data.get(name + "_rows", []))


# ---------- page ----------
st.set_page_config(page_title="Project Initiating", page_icon="📋", layout="wide")
st.title("📋 Initiating & planning a project")
st.caption("Initiating: Charter, Stakeholders, Profile, Risks. Planning: scope, baselines and management plans. The glossary grows as you go.")

with st.sidebar:
    st.header("Your project")
    up = st.file_uploader("Resume from project.json", type="json")
    if up is not None and st.session_state.get("loaded_id") != up.file_id:
        st.session_state["loaded_id"] = up.file_id
        load_snapshot(up)
        st.rerun()
    done = completeness()
    st.markdown("**Initiating**")
    st.progress(sum(done.values()) / len(done), text=f"{sum(done.values())} of {len(done)} complete")
    for label, ok in (("Charter", done["charter"]), ("Stakeholders", done["stakeholders"]),
                      ("Profile", done["profile"]), ("Risk register (draft)", done["risks"]),
                      ("Glossary", done["glossary"])):
        st.write(("✅ " if ok else "⬜ ") + label)
    pdone, preq = planning.step_done(), planning.required_ids()
    st.markdown(f"**Planning** · {S('pl_rigor', 'Lite')} pass")
    st.progress(sum(pdone[i] for i in preq) / len(preq), text=f"{sum(pdone[i] for i in preq)} of {len(preq)} required complete")
    for pid, label, _ in planning.PLAN_STEPS:
        st.write(("✅ " if pdone[pid] else "⬜ ") + label + ("" if pid in preq else " *(optional)*"))
    st.caption("Baselines — " + " · ".join(f"{k} {'✅' if v else '⬜'}" for k, v in planning.baselines().items()))
    st.download_button("Save progress (project.json)", snapshot(), "project.json", "application/json")
    st.divider()
    if ai_bridge.local_claude():
        st.success("AI: using Claude Code on this computer, with your own login.")
    else:
        st.text_input("Anthropic API key (optional)", type="password", key="api_key",
                      help="Only for the 'Draft with AI' buttons. Your own key, kept in this browser session only.")
        st.caption("No key? Use the copy and paste helpers with claude.ai.")

t_init, t_plan, t_export = st.tabs(["Initiating", "Planning", "Review & export"])

with t_init:
    t_setup, t_charter, t_stake, t_profile, t_risk, t_gloss = st.tabs(
        ["① Setup", "② Charter", "③ Stakeholders", "④ Profile", "⑤ Risks", "⑥ Glossary"])

    with t_setup:
        c1, c2 = st.columns(2)
        c1.text_input("Project name", key="s_name")
        c2.text_input("Short name / ID", key="s_short", help="Used in file names and report titles")
        c1.text_input("Planned start (YYYY-MM-DD)", key="s_start")
        c2.text_input("Planned end (YYYY-MM-DD)", key="s_end")
        c1.selectbox("Reporting cadence", ["Monthly", "Bi-weekly", "Weekly"], key="s_cadence",
                     help="Monthly for large projects, weekly or bi-weekly for smaller ones")
        c2.text_input("Currency (ISO code)", key="s_currency", placeholder="GBP")
        c1.text_input("Client's country", key="s_country", help="Its public holidays form the project calendar")
        c2.text_input("Project time zone", key="s_tz", placeholder="Europe/London")
        c1.text_input("Sponsor documents folder", key="s_sponsor_dir")
        c2.text_input("Team documents folder", key="s_team_dir")
        c1.text_input("Prepared by", key="s_author")
        st.toggle("Redact financial details", key="s_redact",
                  help="Masks the charter budget and any currency amounts in the risk register. Full version is the default.")

    with t_charter:
        st.info("Fill what you know; leave the rest as TBC. Draft the empty sections with AI, or one section at a time.")
        with st.expander("Draft all empty sections with AI", expanded=False):
            if not empty_sections():
                st.caption("Every section already has text.")
            elif ai_ready():
                st.button("Draft empty sections", key="ai_all", on_click=ai_draft_all)
            else:
                st.caption("1. Copy this prompt. 2. Run it in Claude. 3. Paste the whole reply below.")
                st.code(charter_prompt(), language=None)
                st.link_button("Open Claude", "https://claude.ai/new")
                st.text_area("Claude's reply", key="c_paste_all", height=140)
                st.button("Apply to charter", on_click=paste_charter)
        if S("ai_note"):
            st.success(S("ai_note"))
        if S("ai_err"):
            st.error(S("ai_err"))
        for key, title, hint in CHARTER:
            st.text_area(title, key="c_" + key, height=110, placeholder=hint)
            with st.expander("AI help", expanded=False):
                if key == "budget" and redact():
                    st.caption("Redaction is on, so no budget details are shared with AI.")
                elif ai_ready():
                    st.button("Draft with AI", key="ai_" + key, on_click=ai_draft, args=(key, title))
                else:
                    st.caption("Copy this into claude.ai, then paste the answer above:")
                    st.code(section_prompt(key, title), language=None)

    with t_stake:
        st.write("Add one row per person or group. Power and Interest (H/M/L) place them on the analysis matrix.")
        table("sh", {"Category": sel(["Internal", "External"]), "Power": sel(HML), "Interest": sel(HML),
                     "Influence": sel(HML),
                     "Current Engagement": sel(["Unaware", "Resistant", "Neutral", "Supportive", "Leading"]),
                     "Classification": sel(["Supporter", "Neutral", "Resistant"])})

    with t_profile:
        c1, c2 = st.columns(2)
        c1.selectbox("Delivery approach", ["Hybrid", "Waterfall", "Agile"], key="p_approach",
                     help="Hybrid when signals are mixed or unclear")
        c2.text_area("Rationale", key="p_rationale", height=90, placeholder="Scope stability, requirement clarity, change tolerance")
        c1.radio("Part of a program?", ["No", "Yes"], key="p_program", horizontal=True)
        c2.text_input("Program / portfolio name", key="p_program_name")
        c1.selectbox("Project stage", ["Idea", "Feasibility", "Requirements", "Design", "Architecture",
                                       "Ready to build", "In delivery"], key="p_stage")
        c1.selectbox("Requirements complete?", ["No", "Partial", "Yes"], key="p_req")
        c1.selectbox("Design complete?", ["No", "Partial", "Yes"], key="p_design")
        c1.selectbox("Architecture complete?", ["No", "Partial", "Yes"], key="p_arch")
        c2.text_area("Dependencies on other projects / workstreams", key="p_deps", height=90)
        c2.text_input("Business PM", key="p_bpm")
        c2.text_input("Internal / Delivery PM", key="p_dpm", help="Leave one blank if a single PM covers both")
        c1.selectbox("Resources assigned?", ["No", "Partial", "Yes"], key="p_resourced")
        c2.text_area("Known roles / names", key="p_roles", height=90)
        c1.radio("Contracts in place (draft or signed)?", ["No", "Yes"], key="p_contracts", horizontal=True)
        if S("p_contracts", "No") == "Yes":
            c1.selectbox("Contract status", ["Draft", "Signed", "Both (some draft, some signed)"], key="p_contract_status")
            c2.text_area("Which contracts?", key="p_contract_notes", height=90,
                         placeholder="e.g. SOW (signed), MSA (draft). No amounts needed.")
        c1.selectbox("Done this type of project before?", ["No", "Yes"], key="p_precedent")
        c2.text_area("Prior projects / reusable assets / lessons learned", key="p_prior", height=90)

    with t_risk:
        st.write("First high-level draft. Add risks top down from the charter's objectives and constraints. "
                 "Every risk needs a **Source**. Set Status to **Open** to accept a risk, or **Closed** with a reason to reject it. "
                 "Appetite and constraint ranking are set later, in planning.")
        st.button("Import risks from Charter §5", on_click=import_charter_risks,
                  help="Adds one Proposed risk per line of charter section 5")
        with st.expander("Suggest more risks with AI", expanded=False):
            if ai_ready():
                st.button("Suggest risks with AI", key="ai_suggest", on_click=ai_risks)
            else:
                st.caption("Copy this into claude.ai, then paste the answer below:")
                st.code(risk_prompt(), language=None)
            st.text_area("Suggested risks (one per line: Title | Category | Statement)", key="r_paste", height=120)
            st.button("Add pasted lines as Proposed risks", on_click=add_pasted_risks)
            if S("ai_note"):
                st.success(S("ai_note"))
            if S("ai_err"):
                st.error(S("ai_err"))
        table("rk", {"Type": sel(["Threat", "Opportunity"]),
                     "Category": sel(["Scope", "Schedule", "Cost", "Quality", "Resource", "Procurement", "Technical",
                                      "External", "Stakeholder", "Governance"]),
                     "Probability": sel(LEVELS), "Impact": sel(LEVELS),
                     "Impact on constraints": sel(["Scope", "Quality", "Time", "Cost", "Multiple"]),
                     "Response strategy": sel(["Avoid", "Transfer", "Mitigate", "Accept"]),
                     "Status": sel(["Proposed", "Open", "Closed"])})
        missing = [r["Title"] for r in risk_rows() if not str(r.get("Source", "")).strip()]
        if missing:
            st.warning("Missing a Source: " + ", ".join(missing))
        if risk_rows():
            view = [{"ID": f"R-{n:03d}", "Risk": r["Title"], "Score": priority(r.get("Probability", ""), r.get("Impact", ""))[0],
                     "Priority": priority(r.get("Probability", ""), r.get("Impact", ""))[1]}
                    for n, r in enumerate(risk_rows(), 1)]
            st.caption("Calculated priority (probability × impact):")
            st.dataframe(pd.DataFrame(view), hide_index=True, width="stretch")

    with t_gloss:
        st.write("The glossary is a living document. Add acronyms, jargon, systems, companies and people "
                 "(first name and last initial). **No financial figures.**")
        g1, g2 = st.columns(2)
        country = S("s_country").lower()
        hint = ("British English" if re.search(r"\buk\b|united kingdom|england|scotland|wales", country)
                else "Canadian English" if "canad" in country
                else "American English" if re.search(r"\bus\b|\busa\b|united states", country) else "")
        lang = g1.selectbox("Language standard", LANGS, key="g_lang",
                            help="If not chosen, the glossary marks it (to confirm)")
        if hint and lang == LANGS[0]:
            g1.caption(f"Suggested from the client's country: {hint}")
        g2.text_input("Spelling and date rules", key="g_rules",
                      placeholder=LANG_RULES.get(lang, "e.g. UK spelling; dates as D Month YYYY"))
        st.button("Add terms from my charter, stakeholders, profile and planning", on_click=prefill_glossary,
                  help="Adds missing terms only. Never changes an existing definition.")
        table("gl", {"Category": sel(GL_CATS)})
        st.text_area("Extra open items to verify (one per line)", key="g_open", height=70)
        bad = [r["Term"] for r in glossary_rows()
               if re.search(r"[£$€]\s?\d", " ".join(str(v) for v in r.values()))]
        if bad:
            st.warning("Financial figures found in: " + ", ".join(bad) + ". Remove them: the glossary holds none.")

with t_plan:
    planning.render_planning()

with t_export:
    if not S("s_name").strip():
        st.warning("Add a project name on the Setup tab first.")
    st.download_button("⬇ Download all documents (ZIP)", build_zip(), f"{S('s_short') or 'project'}-initiating.zip",
                       "application/zip", type="primary", disabled=not S("s_name").strip())
    st.caption("The ZIP contains the process-group folders, your documents, the run log and project.json (re-upload it in the sidebar to resume).")
    for path, text in deliverables().items():
        with st.expander(path):
            st.markdown(text)
