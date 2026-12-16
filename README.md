# pm-initiating-streamlit

Prototype Streamlit chat page that runs the `pm-initiating` skill with the Anthropic API.
Skills live in https://github.com/jlastwood/pmskillsforclaude — clone it and set `PM_SKILLS_DIR` to its `skills/` folder.

```
pip install -r requirements.txt
PM_SKILLS_DIR=../pmskillsforclaude/skills streamlit run pm_initiating_app.py
```
Set `ANTHROPIC_API_KEY` as an env var or in `.streamlit/secrets.toml`.
