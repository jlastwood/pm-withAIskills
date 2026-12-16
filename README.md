# pm-initiating-streamlit

Prototype Streamlit chat page that runs the `pm-initiating` skill with the Anthropic API.
Skills come from https://github.com/jlastwood/pmskillsforclaude, included as the `pmskills/` git submodule.

Clone with `git clone --recurse-submodules <this repo>` (or run `git submodule update --init` afterwards).
To pull newer skills: `git submodule update --remote pmskills`, then commit the new pointer.

```
pip install -r requirements.txt
streamlit run pm_initiating_app.py
```
Set `ANTHROPIC_API_KEY` as an env var or in `.streamlit/secrets.toml`.
