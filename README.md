# pm-initiating-streamlit

Guided web wizard for the **pm-initiating** skill: Setup, Charter, Stakeholders, Profile, then export.

- `app.py` — the clean guided wizard. Works with **no AI and no API key**. Users download a ZIP of Markdown deliverables (charter, stakeholder register and matrix, project profile, run log) and a `project.json` to resume later. Nothing is stored on the server.
- Optional AI: each charter section has a ready-to-paste prompt for claude.ai. Users may also paste **their own** Anthropic API key in the sidebar to enable "Draft with AI".
- `pm_initiating_app.py` — earlier chat prototype that runs the skill itself through the API (needs `ANTHROPIC_API_KEY`).
- `pmskills/` — git submodule of https://github.com/jlastwood/pmskillsforclaude (clone with `--recurse-submodules`).

```
pip install -r requirements.txt
streamlit run app.py
```
