"""Prototype: run the pm-initiating skill from a Streamlit chat page.

Run:  streamlit run pm_initiating_app.py
Needs: pip install streamlit anthropic
Key:   ANTHROPIC_API_KEY in .streamlit/secrets.toml, env var, or the sidebar box.
"""
import os
import re
from pathlib import Path

import anthropic
import streamlit as st

HERE = Path(__file__).parent
SKILLS_DIR = Path(os.environ.get("PM_SKILLS_DIR", HERE / "pmskills" / "skills"))  # git submodule
WORKSPACE_ROOT = Path(os.environ.get("PM_WORKSPACE", HERE / "workspaces"))
MODEL = "claude-sonnet-5-5"
FOLDERS = ["01-Initiating", "02-Planning", "03-Executing", "04-Monitoring", "05-Closing", "_process"]

WEB_NOTES = """
## Running inside a Streamlit web chat
- You are talking to a project manager in a chat page, not a terminal. Ask ONE question at a time.
- No email/Teams/Drive connectors exist here: skip every [connector] input and ask the user instead.
- Use the tools: load_skill (read another skill, e.g. pm-runcontroller, pm-stakeholder), list_files,
  read_file, write_file. Paths are relative to the project workspace root (e.g. 01-Initiating/Project-Charter.md).
- Run-log: create/update _process/pm-initiating-run-log.md with write_file, as the skill describes.
- Show each draft in chat and wait for the user's confirmation before writing the deliverable.
"""

TOOLS = [
    {"name": "load_skill", "description": "Read another PM skill's SKILL.md by name (e.g. pm-runcontroller).",
     "input_schema": {"type": "object", "properties": {"name": {"type": "string"}}, "required": ["name"]}},
    {"name": "list_files", "description": "List files in the project workspace (recursive).",
     "input_schema": {"type": "object", "properties": {}}},
    {"name": "read_file", "description": "Read a text file from the project workspace.",
     "input_schema": {"type": "object", "properties": {"path": {"type": "string"}}, "required": ["path"]}},
    {"name": "write_file", "description": "Write (overwrite) a text file in the project workspace.",
     "input_schema": {"type": "object", "properties": {"path": {"type": "string"}, "content": {"type": "string"}},
                      "required": ["path", "content"]}},
]


def safe_name(s: str) -> str:
    return re.sub(r"[^A-Za-z0-9_-]+", "-", s.strip()).strip("-")


def workspace(project: str) -> Path:
    root = WORKSPACE_ROOT / safe_name(project)
    for f in FOLDERS:
        (root / f).mkdir(parents=True, exist_ok=True)
    return root


def resolve(root: Path, rel: str) -> Path:
    p = (root / rel).resolve()
    if root.resolve() not in p.parents and p != root.resolve():
        raise ValueError("Path escapes the project workspace")
    return p


def run_tool(root: Path, name: str, args: dict) -> str:
    try:
        if name == "load_skill":
            f = SKILLS_DIR / safe_name(args["name"]) / "SKILL.md"
            return f.read_text() if f.exists() else f"No such skill: {args['name']}"
        if name == "list_files":
            files = sorted(str(p.relative_to(root)) for p in root.rglob("*") if p.is_file())
            return "\n".join(files) or "(empty)"
        if name == "read_file":
            p = resolve(root, args["path"])
            return p.read_text() if p.exists() else "File not found"
        if name == "write_file":
            p = resolve(root, args["path"])
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(args["content"])
            return f"Saved {args['path']}"
    except Exception as e:  # return errors to the model rather than crashing the app
        return f"Error: {e}"
    return "Unknown tool"


def system_prompt(redact: bool) -> str:
    skill = (SKILLS_DIR / "pm-initiating" / "SKILL.md").read_text()
    mode = "Financial confidentiality is already decided: " + (
        "REDACTED version - mask financial details." if redact else "FULL version - do not mask.")
    return f"{skill}\n\n{WEB_NOTES}\n{mode}"


def as_dicts(blocks):
    return [b.model_dump(exclude_none=True) for b in blocks]


def agent_turn(client, root, system):
    """Call Claude until it stops asking for tools; render text as it arrives."""
    while True:
        resp = client.messages.create(model=MODEL, max_tokens=4096, system=system,
                                      tools=TOOLS, messages=st.session_state.msgs)
        st.session_state.msgs.append({"role": "assistant", "content": as_dicts(resp.content)})
        for b in resp.content:
            if b.type == "text" and b.text.strip():
                st.chat_message("assistant").markdown(b.text)
        calls = [b for b in resp.content if b.type == "tool_use"]
        if not calls:
            return
        results = []
        for c in calls:
            with st.status(f"{c.name} {c.input.get('path') or c.input.get('name') or ''}", expanded=False):
                out = run_tool(root, c.name, c.input)
                st.code(out[:1500])
            results.append({"type": "tool_result", "tool_use_id": c.id, "content": out})
        st.session_state.msgs.append({"role": "user", "content": results})


def render_history():
    for m in st.session_state.msgs:
        if isinstance(m["content"], str):
            if m["content"] != "__start__":
                st.chat_message(m["role"]).markdown(m["content"])
        elif m["role"] == "assistant":
            for b in m["content"]:
                if b["type"] == "text" and b["text"].strip():
                    st.chat_message("assistant").markdown(b["text"])


st.set_page_config(page_title="PM Initiating", page_icon="📋", layout="wide")
st.title("📋 Initiating — Charter, Stakeholders, Profile")

with st.sidebar:
    try:
        api_key = st.secrets.get("ANTHROPIC_API_KEY")
    except Exception:  # no secrets.toml present
        api_key = None
    api_key = api_key or os.environ.get("ANTHROPIC_API_KEY") or st.text_input("Anthropic API key", type="password")
    project = st.text_input("Project name", placeholder="e.g. Acme CRM Rollout")
    redact = st.toggle("Redact financial details", value=False)
    started = "msgs" in st.session_state
    if st.button("Start / restart run", type="primary", disabled=not (project and api_key)):
        st.session_state.msgs = [{"role": "user", "content": f"Start the Initiating run for project: {project}"}]
        st.session_state.todo = True
        st.session_state.cfg = (project, redact)
        st.rerun()
    if project:
        root = workspace(project)
        st.subheader("Saved files")
        for p in sorted(root.rglob("*.md")):
            st.download_button(str(p.relative_to(root)), p.read_text(), file_name=p.name, key=str(p))

if "msgs" not in st.session_state:
    st.info("Enter a project name and API key in the sidebar, then press **Start / restart run**.")
    st.stop()

project, redact = st.session_state.cfg
root = workspace(project)
client = anthropic.Anthropic(api_key=api_key)
system = system_prompt(redact)
render_history()

if st.session_state.pop("todo", False):
    agent_turn(client, root, system)
    st.rerun()

if prompt := st.chat_input("Your answer…"):
    st.chat_message("user").markdown(prompt)
    st.session_state.msgs.append({"role": "user", "content": prompt})
    agent_turn(client, root, system)
    st.rerun()
