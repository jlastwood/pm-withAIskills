# PM with AI Skills

<a href="https://buymeacoffee.com/thepmmonitor"><img src="https://cdn.buymeacoffee.com/buttons/v2/default-yellow.png" alt="Buy Me a Coffee" height="40"></a>

A guided web wizard that walks you through project **Initiating** and **Planning**, based on the `pm-initiating` and `pm-planning` skills from [PM Skills for Claude](https://github.com/jlastwood/pmskillsforclaude).

It works with **no AI and no API key**.

## What it covers

- **Initiating:** setup, charter, stakeholders, profile (including contracts), draft risk register and glossary.
- **Planning:** 14 steps in Lite or Full mode, covering approach, scope, requirements, security and design, WBS, estimates, resources, schedule, cost, quality, communications, risk, procurement and change control.
- **Review & export:** a ZIP of Markdown deliverables and a `project.json` you can upload later to resume.

## Optional AI

Each charter section has a ready-to-paste prompt for claude.ai. You can also paste **your own** Anthropic API key in the sidebar to enable "Draft with AI".

## Run it

```
git clone --recurse-submodules https://github.com/jlastwood/pm-withAIskills.git
cd pm-withAIskills
pip install -r requirements.txt
streamlit run app.py
```

## Files

- `app.py` — the wizard: Initiating, export and sidebar progress.
- `planning.py` — the Planning steps and documents.
- `common.py` — shared helpers.
- `pm_initiating_app.py` — earlier chat prototype that runs the skill through the API (needs `ANTHROPIC_API_KEY`).
- `pmskills/` — git submodule of the skills repo.

## Licence

[Apache 2.0](LICENSE). You are free to use, change and share this, including commercially, as long as you keep the [NOTICE](NOTICE) and credit **Janet Astwood** with a link to this repo.
