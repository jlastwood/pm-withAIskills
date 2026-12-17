"""Planning (pm-planning): guided steps, document builders and completeness checks."""
import datetime as dt
import math
import re

import streamlit as st

from common import *  # noqa: F401,F403  (shared helpers, schemas, st, pd, re)

TIERS = ["Core team", "Internal team", "Client", "Others (external)"]
ZERO_COST = {TIERS[2], TIERS[3]}  # client and external effort is zero cost to the project
LEVELS_R = ["Senior / Managerial", "Intermediate"]
MOSCOW = ["Must", "Should", "Could", "Won't"]
CONTRACT_TYPES = ["Fixed price", "Time & materials", "Cost-plus", "Other"]
NA = "— not answered —"

# (id, label, required on a Lite pass)
PLAN_STEPS = [
    ("approach", "Approach", True), ("scope", "Scope", True), ("reqs", "Requirements", True),
    ("secdesign", "Security & design", False), ("wbs", "WBS", True), ("est", "Estimates", True),
    ("res", "Resources", False), ("sched", "Schedule", True), ("cost", "Cost", False),
    ("quality", "Quality", False), ("comms", "Tools & communications", False), ("risk", "Risk plan", True),
    ("proc", "Procurement", False), ("gov", "Change & decisions", False),
]


# ---------- data access ----------
def R(name: str, key: str) -> list:
    return [r for r in S(name + "_rows", []) if str(r.get(key, "") or "").strip()]


def num(v) -> float:
    try:
        return float(v)
    except (TypeError, ValueError):
        return 0.0


def parse_date(s):
    try:
        return dt.date.fromisoformat(str(s).strip())
    except ValueError:
        return None


def money(x: float) -> str:
    return REDACTED if redact() else f"{S('s_currency')} {x:,.0f}".strip()


def head(title: str) -> str:
    return f"# {title} — {S('s_name')}\n\n"


def leaves() -> list:
    rows = R("wb", "WBS ID")
    ids = [str(r["WBS ID"]).strip() for r in rows]
    return [r for r in rows if not any(o.startswith(str(r["WBS ID"]).strip() + ".") for o in ids)]


# ---------- calculations ----------
def tier_totals() -> dict:
    t = {x: 0.0 for x in TIERS}
    for r in R("es", "Activity"):
        t[r.get("Tier") if r.get("Tier") in t else TIERS[1]] += num(r.get("Effort (days)"))
    return t


def holidays() -> set:
    return {d for d in (parse_date(l) for l in S("pl_hol").splitlines()) if d}


def is_work(d: dt.date, hol: set) -> bool:
    return d.weekday() < 5 and d not in hol


def next_work(d: dt.date, hol: set) -> dt.date:
    while not is_work(d, hol):
        d += dt.timedelta(days=1)
    return d


def add_work(start: dt.date, n: int, hol: set) -> dt.date:
    d, left = start, max(n, 1) - 1
    while left > 0:
        d += dt.timedelta(days=1)
        if is_work(d, hol):
            left -= 1
    return d


def schedule() -> list:
    rows, start0, hol = R("sc", "Activity"), parse_date(S("s_start")), holidays()
    if not rows or not start0:
        return []
    items = []
    for i, r in enumerate(rows, 1):
        eff = num(r.get("Effort (days)"))
        cap = max(num(r.get("Resources")) or 1, 0.1) * ((num(r.get("Availability %")) or 100) / 100)
        preds = [p.upper() for p in re.split(r"[,\s;]+", str(r.get("Predecessors") or "")) if p]
        items.append({"ID": f"A-{i:02d}", "Activity": r["Activity"], "Duration": max(1, math.ceil(eff / cap)) if eff else 1,
                      "preds": preds})
    by = {x["ID"]: x for x in items}
    for _ in range(len(items) + 1):
        moved = False
        for x in items:
            ps = [by[p] for p in x["preds"] if p in by]
            if "Finish" in x or any("Finish" not in p for p in ps):
                continue
            s = next_work(start0 if not ps else max(p["Finish"] for p in ps) + dt.timedelta(days=1), hol)
            x["Start"], x["Finish"] = s, add_work(s, x["Duration"], hol)
            moved = True
        if not moved:
            break
    return items


def schedule_end():
    done = [x["Finish"] for x in schedule() if "Finish" in x]
    return max(done) if done else None


def contingency_finish():
    end, start = schedule_end(), parse_date(S("s_start"))
    if not end or not start:
        return None, 0
    hol, d, days = holidays(), start, 0
    while d <= end:
        days += is_work(d, hol)
        d += dt.timedelta(days=1)
    extra = math.ceil(days * num(S("pl_sched_cont", 10.0)) / 100)
    return add_work(next_work(end + dt.timedelta(days=1), hol), extra, hol) if extra else end, extra


def role_level(role) -> str:
    for r in R("rs", "Role"):
        if r["Role"] == role:
            return r.get("Level") or LEVELS_R[1]
    return LEVELS_R[1]


def rate(level: str) -> float:
    return num(S("pl_rate_senior", 100.0)) if str(level).startswith("Senior") else num(S("pl_rate_inter", 50.0))


def labour() -> dict:
    out = {t: [0.0, 0.0] for t in TIERS}
    for r in R("es", "Activity"):
        t = r.get("Tier") if r.get("Tier") in out else TIERS[1]
        days = num(r.get("Effort (days)"))
        out[t][0] += days
        if t not in ZERO_COST:
            out[t][1] += days * num(S("pl_hours", 8.0)) * rate(role_level(r.get("Role")))
    return out


def project_months() -> int:
    s, e = parse_date(S("s_start")), parse_date(S("s_end")) or schedule_end()
    return max(1, round((e - s).days / 30.4)) if s and e else 1


def cost_totals():
    lab = sum(v[1] for v in labour().values())
    nl = sum(num(r.get("Monthly cost")) * (num(r.get("Quantity / users")) or 1) * project_months()
             for r in R("nl", "Item") if r.get("Borne by") != "Client")
    sub = lab + nl
    cont = sub * num(S("pl_cost_cont", 10.0)) / 100
    return lab, nl, sub, cont, sub + cont


# ---------- completeness ----------
def step_done() -> dict:
    return {
        "approach": bool(S("pl_pmp_notes").strip()),
        "scope": bool(S("pl_scope_stmt").strip()) and bool(R("ep", "Deliverable")),
        "reqs": bool(R("rq", "Requirement")),
        "secdesign": bool(S("pl_sec_req").strip()) or any(S(f"pl_des_{k}").strip() for k in "adior"),
        "wbs": bool(R("wb", "WBS ID")),
        "est": bool(R("es", "Activity")) and sum(tier_totals().values()) > 0,
        "res": bool(R("rs", "Role")),
        "sched": schedule_end() is not None,
        "cost": bool(R("es", "Activity")) and bool(R("rs", "Role")),
        "quality": bool(S("pl_q_dod").strip()),
        "comms": bool(R("tl", "Tool")) and bool(R("cm", "Audience")),
        "risk": S("pl_appetite", APPETITES[0]) != APPETITES[0] and bool(risk_ranking()),
        "proc": S("pl_proc_buy", NA) != NA and S("pl_proc_third", NA) != NA,
        "gov": bool(S("pl_chg_process").strip()) and bool(S("pl_dec_approach").strip()),
    }


def required_ids() -> list:
    return [i for i, _, req in PLAN_STEPS if req or S("pl_rigor", "Lite") == "Full"]


def baselines() -> dict:
    d = step_done()
    return {"Scope": d["scope"] and d["wbs"], "Schedule": d["sched"], "Cost": d["cost"] and d["est"]}


# ---------- document builders ----------
def pmp_md() -> str:
    d, b = step_done(), baselines()
    end, extra = contingency_finish()
    lab, nl, sub, cont, total = cost_totals()
    mark = lambda ok: "Set" if ok else "Not yet set"
    return (head("Project Management Plan") +
            f"## Approach\n- Delivery approach: **{S('p_approach', 'Hybrid')}**\n- Planning rigor: {S('pl_rigor', 'Lite')}\n"
            f"- Executing, monitoring and changing the plan: {S('pl_pmp_notes') or 'TBC'}\n\n"
            f"## Baselines\n| Baseline | Status | Detail |\n|---|---|---|\n"
            f"| Scope | {mark(b['Scope'])} | Scope statement, WBS and WBS dictionary |\n"
            f"| Schedule | {mark(b['Schedule'])} | Finish {schedule_end() or 'TBC'}; with contingency {end or 'TBC'} |\n"
            f"| Cost | {mark(b['Cost'])} | Total with contingency {money(total)} (internal only) |\n\n"
            "## Subsidiary plans\n" + "\n".join(f"- {label}: {'drafted' if d[i] else 'pending'}" for i, label, _ in PLAN_STEPS) +
            f"\n\n## Security\n{S('pl_sec_req') or 'TBC'}\n\n## Quality\nDefinition of Done: {S('pl_q_dod') or 'TBC'}\n\n"
            f"## Tools and Technology\n{len(R('tl', 'Tool'))} tools recorded.\n\n"
            f"## Procurement\nMaterial resources: {S('pl_proc_buy', NA)}. Third parties: {S('pl_proc_third', NA)}.\n\n"
            f"## Change Management\n{S('pl_chg_process') or 'TBC'}\n\n## Decision Management\n{S('pl_dec_approach') or 'TBC'}\n\n"
            f"{version_line()}\n")


def scope_md() -> str:
    return (head("Project Scope Statement") + f"## Scope\n{S('pl_scope_stmt') or 'TBC'}\n\n## Out of scope\n{S('pl_scope_out') or 'TBC'}\n\n"
            "## Major deliverables (epic level)\n" + md_table(COLS["ep"], R("ep", "Deliverable")) + f"\n\n{version_line()}\n")


def requirements_md() -> str:
    rows = [{"ID": f"REQ-{n:03d}", **r} for n, r in enumerate(R("rq", "Requirement"), 1)]
    prd = md_table(["ID"] + COLS["rq"], rows)
    rtm = md_table(["ID", "Requirement", "Source", "Deliverable", "Acceptance / test"], rows)
    return prd, rtm


def wbs_md() -> str:
    lines = []
    for r in R("wb", "WBS ID"):
        wid = str(r["WBS ID"]).strip()
        lines.append("  " * (wid.count(".")) + f"- **{wid}** {r.get('Name', '')}")
    return head("Work Breakdown Structure") + "\n".join(lines) + f"\n\n{version_line()}\n"


def estimates_md() -> str:
    t = tier_totals()
    sub = "\n".join(f"| {k} | {v:g} |" for k, v in t.items())
    return (head("Effort Estimates") + f"Method: {S('pl_est_method', 'Model estimate')}\n\n"
            + md_table(COLS["es"], R("es", "Activity")) + f"\n\n## Subtotals by tier (days)\n| Tier | Days |\n|---|---|\n{sub}\n| **Grand total** | {sum(t.values()):g} |\n"
            "\nClient and external effort is zero cost to the project but is shown so the full commitment is visible.\n\n" + version_line() + "\n")


def work_package_md() -> str:
    groups = {}
    for r in R("es", "Activity"):
        groups.setdefault(str(r.get("Iteration") or "Unassigned"), []).append(r)
    out = [head("Work Package Plan")]
    for it in sorted(groups):
        rows = groups[it]
        out.append(f"## Iteration / phase: {it}\nEffort: {sum(num(r.get('Effort (days)')) for r in rows):g} person-days\n\n"
                   + md_table(["WBS ID", "Activity", "Role", "Effort (days)"], rows) + "\n")
    return "\n".join(out) + version_line() + "\n"


def schedule_md() -> str:
    rows = [{"ID": x["ID"], "Activity": x["Activity"], "Duration (days)": x["Duration"], "Predecessors": ", ".join(x["preds"]),
             "Start": x.get("Start", "—"), "Finish": x.get("Finish", "—")} for x in schedule()]
    end, extra = contingency_finish()
    return (head("Project Schedule") + f"Calendar: weekends and {len(holidays())} listed holidays are non-working. Start {S('s_start') or 'TBC'}.\n\n"
            + md_table(["ID", "Activity", "Duration (days)", "Predecessors", "Start", "Finish"], rows)
            + f"\n\nSchedule finish: **{schedule_end() or 'TBC'}**. Contingency: {S('pl_sched_cont', 10.0):g}% ({extra} working days) "
            f"→ finish with contingency **{end or 'TBC'}**.\n\n{version_line()}\n")


def cost_md() -> str:
    lab = labour()
    rows = "\n".join(f"| {t} | {v[0]:g} | {money(v[1])} |" for t, v in lab.items())
    tl, nl, sub, cont, total = cost_totals()
    return (head("Cost Baseline") + "**Internal only — do not share with the client.**\n\n"
            f"Rate card: senior & managerial {money(num(S('pl_rate_senior', 100.0)))}/hr, intermediate "
            f"{money(num(S('pl_rate_inter', 50.0)))}/hr; {S('pl_hours', 8.0):g} hours/day.\n\n"
            f"| Tier | Effort (days) | Labour cost |\n|---|---|---|\n{rows}\n\n"
            f"- Labour: {money(tl)}\n- Non-labour recurring ({project_months()} months): {money(nl)}\n- Subtotal: {money(sub)}\n"
            f"- Contingency reserve ({S('pl_cost_cont', 10.0):g}%): {money(cont)}\n- **Cost baseline: {money(total)}**\n"
            f"- Tolerance tracked by cost reports: ±{S('pl_cost_tol', 10.0):g}%\n\n{version_line()}\n")


def resources_md() -> str:
    return (head("Resource Management Plan") + md_table(COLS["rs"], R("rs", "Role")) + f"\n\n{version_line()}\n",
            head("Responsibility Assignment Matrix") + md_table(COLS["ra"], R("ra", "Work package")) + f"\n\n{version_line()}\n")


def quality_md() -> str:
    return (head("Quality Management Plan") + f"## Quality policy and standards\n{S('pl_q_policy') or 'TBC'}\n\n## Definition of Done\n{S('pl_q_dod') or 'TBC'}\n\n"
            f"## Test approach (QA vs QC)\n{S('pl_q_approach') or 'TBC'}\n\n## Quality gates per iteration\n{S('pl_q_gates') or 'TBC'}\n\n{version_line()}\n")


def risk_plan_md() -> str:
    grid = "\n".join(f"| **{p}** | " + " | ".join(MATRIX[p]) + " |" for p in reversed(LEVELS))
    return (head("Risk Management Plan") + f"{risk_setup_note()}\n\n## Approach\n{S('pl_risk_approach') or 'TBC'}\n\n"
            f"The Risk Register (04-Monitoring/Risk-Register.md) holds the risks and responses.\n\n{version_line()}\n",
            head("Probability and Impact Matrix") + "| P \\ I | " + " | ".join(LEVELS) + " |\n|---|" + "---|" * 5 + "\n" + grid + "\n")


def procurement_md() -> str:
    return (head("Procurement Management Plan") + f"- Material resources to buy: {S('pl_proc_buy', NA)}\n- Third-party delivery: {S('pl_proc_third', NA)}\n"
            f"- Contract type: {S('pl_proc_type', CONTRACT_TYPES[0])}\n- Make or buy: {S('pl_proc_make') or 'TBC'}\n"
            f"- Procurement starts: {S('pl_proc_timing') or 'start of execution'}\n\n{version_line()}\n",
            head("Source Selection Criteria") + md_table(COLS["ps"], R("ps", "Criterion")) + f"\n\n{version_line()}\n")


def stakeholder_plan_md() -> str:
    strat = {"Manage Closely": "Partner and engage actively", "Keep Satisfied": "Keep satisfied", "Keep Informed": "Keep informed", "Monitor": "Monitor"}
    rows = []
    for r in register_rows():
        hp, hi = r.get("Power") == "H", r.get("Interest") == "H"
        q = "Manage Closely" if hp and hi else "Keep Satisfied" if hp else "Keep Informed" if hi else "Monitor"
        rows.append({"ID": r["ID"], "Name": r["Name"], "Current engagement": r.get("Current Engagement"), "Quadrant": q, "Strategy": strat[q]})
    return head("Stakeholder Management Plan") + md_table(["ID", "Name", "Current engagement", "Quadrant", "Strategy"], rows) + f"\n\n{version_line()}\n"


def change_md() -> str:
    return (head("Change Management Plan") + f"## Change Control Board\n{S('pl_chg_ccb') or 'TBC'}\n\n## Thresholds needing approval\n{S('pl_chg_threshold') or 'TBC'}\n\n"
            f"## Process\nIdentify → assess → approve → implement.\n{S('pl_chg_process') or 'TBC'}\n\n{version_line()}\n")


def planning_docs() -> dict:
    d, docs = step_done(), {"02-Planning/Project-Management-Plan.md": pmp_md()}
    if d["scope"]:
        docs["02-Planning/Project-Scope-Statement.md"] = scope_md()
        docs["02-Planning/Assumption-and-Constraint-Log.md"] = head("Assumption and Constraint Log") + md_table(COLS["pa"], R("pa", "Description")) + f"\n\n{version_line()}\n"
    if d["reqs"]:
        prd, rtm = requirements_md()
        docs["02-Planning/Product-Requirements-Document.md"] = head("Product Requirements Document") + prd + f"\n\n{version_line()}\n"
        docs["02-Planning/Requirements-Traceability-Matrix.md"] = head("Requirements Traceability Matrix") + rtm + f"\n\n{version_line()}\n"
    if S("pl_sec_req").strip():
        docs["02-Planning/Security-Requirements.md"] = (head("Security Requirements") + f"## Constraints\n{S('pl_sec_con') or 'TBC'}\n\n## Goals\n{S('pl_sec_goal') or 'TBC'}\n\n## Requirements\n{S('pl_sec_req')}\n\n{version_line()}\n")
    des = {"a": "Systems architecture", "d": "Data model", "i": "User interface", "o": "Outputs and reports", "r": "Security design"}
    if any(S(f"pl_des_{k}").strip() for k in des):
        docs["02-Planning/Design/Design-Summary.md"] = head("Design Summary") + "\n".join(f"## {v}\n{S(f'pl_des_{k}') or 'Not applicable'}\n" for k, v in des.items()) + f"\n{version_line()}\n"
    if d["wbs"]:
        docs["02-Planning/WBS.md"] = wbs_md()
        docs["02-Planning/WBS-Dictionary.md"] = head("WBS Dictionary") + md_table(COLS["wb"], R("wb", "WBS ID")) + f"\n\n{version_line()}\n"
    if d["est"]:
        docs["02-Planning/Effort-Estimates.md"] = estimates_md()
        docs["02-Planning/Work-Package-Plan.md"] = work_package_md()
    if d["res"]:
        docs["02-Planning/Resource-Management-Plan.md"], docs["02-Planning/Responsibility-Assignment-Matrix.md"] = resources_md()
    if d["sched"]:
        docs["02-Planning/Project-Schedule.md"] = schedule_md()
    if d["cost"]:
        docs["02-Planning/Cost-Baseline.md"] = cost_md()
    if d["quality"]:
        docs["02-Planning/Quality-Management-Plan.md"] = quality_md()
        docs["02-Planning/Quality-Metrics.md"] = head("Quality Metrics") + md_table(COLS["qm"], R("qm", "Metric")) + f"\n\n{version_line()}\n"
    if R("tl", "Tool"):
        docs["02-Planning/Tools-and-Technology.md"] = head("Tools and Technology") + md_table(COLS["tl"], R("tl", "Tool")) + f"\n\n{version_line()}\n"
    if R("cm", "Audience"):
        docs["02-Planning/Communications-Management-Plan.md"] = head("Communications Management Plan") + md_table(COLS["cm"], R("cm", "Audience")) + f"\n\n{version_line()}\n"
    if d["risk"]:
        docs["02-Planning/Risk-Management-Plan.md"], docs["02-Planning/Probability-and-Impact-Matrix.md"] = risk_plan_md()
    if d["proc"]:
        docs["02-Planning/Procurement-Management-Plan.md"], docs["02-Planning/Source-Selection-Criteria.md"] = procurement_md()
    if register_rows():
        docs["02-Planning/Stakeholder-Management-Plan.md"] = stakeholder_plan_md()
    if d["gov"]:
        docs["02-Planning/Change-Management-Plan.md"] = change_md()
        docs["04-Monitoring/Change-Register.md"] = head("Change Register") + "| ID | Change | Raised | Impact | Decision | Status |\n|---|---|---|---|---|---|\n"
        docs["03-Executing/Decision-Log.md"] = (head("Decision Log") + f"Approach: {S('pl_dec_approach')}\n\n| ID | Decision | Date | Decided by | Rationale |\n|---|---|---|---|---|\n")
    docs["_process/pm-planning-run-log.md"] = run_log()
    return docs


def run_log() -> str:
    d, now = step_done(), dt.datetime.now().strftime("%Y-%m-%d %H:%M")
    req = set(required_ids())
    rows = "\n".join(f"| {n} | {label} | {'Done' if d[i] else ('Pending' if i in req else 'Skipped (lite pass)')} | {now if d[i] else ''} |"
                     for n, (i, label, _) in enumerate(PLAN_STEPS, 1))
    return f"# pm-planning run log — {S('s_name')}\n\n| Step | Process | Status | Timestamp |\n|---|---|---|---|\n{rows}\n\nRigor: {S('pl_rigor', 'Lite')}. Redaction: {'on' if redact() else 'off'}.\n"


# ---------- button callbacks ----------
def copy_scope():
    if not S("pl_scope_stmt").strip():
        st.session_state["pl_scope_stmt"] = S("c_description")


def est_from_wbs():
    rows, have = list(S("es_rows", [])), {str(r.get("WBS ID")) for r in S("es_rows", [])}
    for r in leaves():
        if str(r["WBS ID"]).strip() not in have:
            rows.append({"WBS ID": str(r["WBS ID"]).strip(), "Activity": r.get("Name", ""), "Tier": TIERS[1]})
    set_table("es", rows)


def roles_from_est():
    rows, have = list(S("rs_rows", [])), {str(r.get("Role")) for r in S("rs_rows", [])}
    for r in R("es", "Role"):
        if r["Role"] not in have:
            rows.append({"Role": r["Role"], "Tier": r.get("Tier") or TIERS[1], "Level": LEVELS_R[1]})
            have.add(r["Role"])
    set_table("rs", rows)


def ram_from_wbs():
    rows, have = list(S("ra_rows", [])), {str(r.get("Work package")) for r in S("ra_rows", [])}
    for r in leaves():
        label = f"{str(r['WBS ID']).strip()} {r.get('Name', '')}".strip()
        if label not in have:
            rows.append({"Work package": label})
    set_table("ra", rows)


def sched_from_est(chain: bool = False):
    rows = []
    for r in R("es", "Activity"):
        rows.append({"Activity": f"{r.get('WBS ID', '')} {r['Activity']}".strip(), "Effort (days)": num(r.get("Effort (days)")) or None,
                     "Resources": 1, "Availability %": 100, "Predecessors": f"A-{len(rows):02d}" if chain and rows else ""})
    set_table("sc", rows)


# ---------- UI ----------
def step_header(title: str, text: str):
    st.subheader(title)
    st.caption(text)


def render_planning():
    st.info("Planning builds on Initiating. Work the groups left to right. On a **Lite** pass only the starred steps are needed.")
    g1, g2, g3, g4 = st.tabs(["A · Scope & design", "B · Baselines", "C · Management plans", "D · Review"])

    with g1:
        a, b, c, d = st.tabs(["① Approach", "② Scope *", "③ Requirements *", "④ Security & design"])
        with a:
            step_header("Approach & Project Management Plan", "Decide the life cycle and how much rigor you need.")
            st.selectbox("Planning rigor", ["Lite", "Full"], key="pl_rigor",
                         help="Lite: charter-level plans, WBS, schedule and risk plan. Full: every subsidiary plan.")
            st.write(f"Delivery approach from the Profile: **{S('p_approach', 'Hybrid')}**")
            st.text_area("How will the plan be executed, monitored and changed?", key="pl_pmp_notes", height=110)
        with b:
            step_header("Scope", "High-level scope straight from the charter, before detailed requirements.")
            st.button("Copy from charter §4", on_click=copy_scope, help="Only fills an empty box")
            st.text_area("Scope statement", key="pl_scope_stmt", height=120)
            st.text_area("Out of scope", key="pl_scope_out", height=80)
            st.write("**Major deliverables (epic level)**")
            table("ep", {})
            st.write("**Assumptions & constraints**")
            table("pa", {"Type": sel(["Assumption", "Constraint"]), "Status": sel(["Open", "Validated", "Closed"])})
        with c:
            step_header("Requirements", "Detailed requirements traced to a source, a deliverable and a test.")
            table("rq", {"Priority": sel(MOSCOW)})
            st.caption("IDs (REQ-001…) are numbered automatically on export.")
        with d:
            step_header("Security & design", "Record security constraints and goals; summarise design areas. Optional on a Lite pass.")
            st.text_area("Security constraints", key="pl_sec_con", height=70)
            st.text_area("Security goals", key="pl_sec_goal", height=70)
            st.text_area("Security requirements", key="pl_sec_req", height=90)
            st.write("**Design summary** (leave blank if not applicable; keep high level on agile projects)")
            for k, label in (("a", "Systems architecture"), ("d", "Data model"), ("i", "User interface"),
                             ("o", "Outputs and reports"), ("r", "Security design")):
                st.text_area(label, key=f"pl_des_{k}", height=70)

    with g2:
        e, f, g, h, i = st.tabs(["⑤ WBS *", "⑥ Estimates *", "⑦ Resources", "⑧ Schedule *", "⑨ Cost"])
        with e:
            step_header("Work Breakdown Structure", "Decompose deliverables to work packages. Use dotted IDs: 1, 1.1, 1.1.1. Lowest level = work package.")
            table("wb", {})
        with f:
            step_header("Effort estimates", "Estimate every activity, including client and external effort. Split activities when a different role is needed.")
            st.selectbox("Estimation method", ["Model estimate", "Expert estimate sheet", "Uniform factor (1 day each)"], key="pl_est_method")
            st.button("Add a row per WBS work package", on_click=est_from_wbs)
            table("es", {"Tier": sel(TIERS), "Effort (days)": st.column_config.NumberColumn(min_value=0)})
            st.caption("Iteration groups activities into work packages and delivery iterations (e.g. 1, 2, 3).")
            t = tier_totals()
            st.dataframe(pd.DataFrame({"Tier": list(t) + ["Grand total"], "Days": list(t.values()) + [sum(t.values())]}), hide_index=True, width="stretch")
            ids = {str(r["WBS ID"]).strip() for r in leaves()}
            odd = sorted({str(r.get("WBS ID")) for r in R("es", "Activity") if str(r.get("WBS ID") or "").strip() not in ids and r.get("WBS ID")})
            if odd:
                st.warning("Estimates reference WBS IDs that aren't work packages: " + ", ".join(odd))
            missing = sorted(ids - {str(r.get("WBS ID")) for r in R("es", "Activity")})
            if missing and R("es", "Activity"):
                st.warning("Work packages with no estimate: " + ", ".join(missing))
        with g:
            step_header("Resources", "Roles, tiers and levels. Levels drive the cost rate card.")
            st.button("Add roles from estimates", on_click=roles_from_est)
            table("rs", {"Tier": sel(TIERS), "Level": sel(LEVELS_R), "Allocation %": st.column_config.NumberColumn(min_value=0, max_value=100)})
            st.write("**Responsibility assignment (RACI)**")
            st.button("Add work packages from WBS", on_click=ram_from_wbs)
            table("ra", {})
        with h:
            step_header("Schedule", "Duration = effort ÷ (resources × availability). Dates skip weekends and listed holidays.")
            if not parse_date(S("s_start")):
                st.warning("Set a valid planned start date (YYYY-MM-DD) on Initiating → Setup.")
            c1, c2 = st.columns(2)
            c1.text_area("Non-working days (client's holidays), one YYYY-MM-DD per line", key="pl_hol", height=90)
            c2.number_input("Schedule contingency %", min_value=0.0, max_value=100.0, value=10.0, key="pl_sched_cont")
            b1, b2 = st.columns(2)
            b1.button("Build from estimates (parallel)", on_click=sched_from_est)
            b2.button("Build from estimates (in sequence)", on_click=sched_from_est, args=(True,))
            table("sc", {"Effort (days)": st.column_config.NumberColumn(min_value=0), "Resources": st.column_config.NumberColumn(min_value=0),
                         "Availability %": st.column_config.NumberColumn(min_value=0, max_value=100)})
            st.caption("Predecessors: activity IDs A-01, A-02… (finish-to-start), comma separated. Blank = starts at project start.")
            if schedule():
                view = [{"ID": x["ID"], "Activity": x["Activity"], "Days": x["Duration"], "Start": x.get("Start"), "Finish": x.get("Finish")} for x in schedule()]
                st.dataframe(pd.DataFrame(view), hide_index=True, width="stretch")
                end, extra = contingency_finish()
                st.success(f"Finish {schedule_end()}; with {extra} working days of contingency: {end}")
        with i:
            step_header("Cost", "Rate card × effort, plus recurring non-labour costs and contingency. Internal only.")
            c1, c2, c3 = st.columns(3)
            c1.number_input("Senior & managerial rate / hour", min_value=0.0, value=100.0, key="pl_rate_senior")
            c2.number_input("Intermediate rate / hour", min_value=0.0, value=50.0, key="pl_rate_inter")
            c3.number_input("Hours per day", min_value=1.0, max_value=24.0, value=8.0, key="pl_hours")
            c1.number_input("Contingency reserve %", min_value=0.0, value=10.0, key="pl_cost_cont")
            c2.number_input("Cost tolerance ± %", min_value=0.0, value=10.0, key="pl_cost_tol")
            st.write("**Recurring non-labour costs** (e.g. hosting, licences)")
            table("nl", {"Monthly cost": st.column_config.NumberColumn(min_value=0), "Borne by": sel(["Project", "Client"])})
            lab, nl, sub, cont, total = cost_totals()
            st.dataframe(pd.DataFrame({"Item": ["Labour", "Non-labour", "Subtotal", "Contingency", "Cost baseline"],
                                       "Amount": [money(lab), money(nl), money(sub), money(cont), money(total)]}), hide_index=True, width="stretch")
            st.caption("Client and external effort costs the project nothing. Roles without a Level use the intermediate rate.")

    with g3:
        j, k, l, m, n = st.tabs(["⑩ Quality", "⑪ Tools & comms", "⑫ Risk plan *", "⑬ Procurement", "⑭ Change & decisions"])
        with j:
            step_header("Quality", "Policy, Definition of Done, test approach and metrics.")
            st.text_area("Quality policy and standards", key="pl_q_policy", height=80)
            st.text_area("Definition of Done", key="pl_q_dod", height=90)
            st.text_area("Test approach (QA vs QC)", key="pl_q_approach", height=90)
            st.text_area("Quality gates per iteration", key="pl_q_gates", height=70)
            table("qm", {})
        with k:
            step_header("Tools & communications", "Decide the tools first, then who needs what, how often and where.")
            st.write("**Tools and technology**")
            table("tl", {"Category": sel(["Product environment", "CRM / finance", "Source control", "Test cases & bugs", "Tasks",
                                          "Meetings", "Email", "AI support", "Documents", "Other"])})
            st.write("**Communications**")
            st.button("Add a row per stakeholder", key="cm_fill", on_click=lambda: set_table("cm", list(S("cm_rows", [])) + [
                {"Audience": r["Name"], "Owner": S("p_bpm") or S("p_dpm")} for r in register_rows()
                if r["Name"] not in {x.get("Audience") for x in S("cm_rows", [])}]))
            table("cm", {})
        with l:
            step_header("Risk plan", "Set the appetite and rank the four constraints. The register stays under Initiating → Risks.")
            st.selectbox("Stakeholder risk appetite", APPETITES, key="pl_appetite")
            cols = st.columns(4)
            for n_, col in enumerate(cols, 1):
                col.selectbox(f"Constraint rank {n_}", ["—"] + CONSTRAINTS, key=f"pl_rank_{n_}", help="1 = protected most")
            if any(S(f"pl_rank_{x}", "—") != "—" for x in range(1, 5)) and not risk_ranking():
                st.warning("Use each of Scope, Time, Cost and Quality exactly once.")
            st.text_area("Risk approach and categories", key="pl_risk_approach", height=90)
            rr = risk_rows()
            open_ = [r for r in rr if r.get("Status") in ("Proposed", "Open")]
            gaps = [r["Title"] for r in open_ if not (r.get("Owner") and r.get("Response strategy") and r.get("Probability") and r.get("Impact"))]
            st.metric("Risks in the register", len(rr))
            if gaps:
                st.warning("Still need an owner, probability, impact and response: " + ", ".join(gaps))
        with m:
            step_header("Procurement", "A short strategy interview. Optional on a Lite pass.")
            st.selectbox("Do you need to buy material resources (hardware, licences, hosting)?", [NA, "No", "Yes"], key="pl_proc_buy")
            st.selectbox("Will third parties deliver part of the work?", [NA, "No", "Yes"], key="pl_proc_third")
            st.selectbox("Contract type", CONTRACT_TYPES, key="pl_proc_type")
            st.text_area("Make or buy decisions", key="pl_proc_make", height=70)
            st.text_input("When must procurement start?", key="pl_proc_timing", placeholder="Start of execution")
            st.write("**Source selection criteria**")
            table("ps", {"Weight %": st.column_config.NumberColumn(min_value=0, max_value=100)})
        with n:
            step_header("Change control & decisions", "How changes and decisions are approved and recorded.")
            st.text_area("Change Control Board (who sits on it)", key="pl_chg_ccb", height=70)
            st.text_area("What needs approval (thresholds for cost, time, scope)", key="pl_chg_threshold", height=70)
            st.text_area("Change process", key="pl_chg_process", height=90, placeholder="Who raises, who assesses, who approves, how it is recorded")
            st.text_area("Decision management approach", key="pl_dec_approach", height=90)

    with g4:
        b = baselines()
        st.write("**Baselines**")
        st.table(pd.DataFrame({"Baseline": list(b), "Status": ["✅ Set" if v else "⬜ Not yet" for v in b.values()]}))
        if b["Schedule"]:
            end, extra = contingency_finish()
            st.write(f"Schedule finish **{schedule_end()}**, with contingency **{end}**.")
        if b["Cost"]:
            st.write(f"Cost baseline **{money(cost_totals()[4])}** (internal only).")
        st.caption("All planning documents are in the Review & export tab and the ZIP.")
