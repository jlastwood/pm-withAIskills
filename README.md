# PM with AI Skills

<a href="https://buymeacoffee.com/thepmmonitor"><img src="https://cdn.buymeacoffee.com/buttons/v2/default-yellow.png" alt="Buy Me a Coffee" height="40"></a>

A guided web wizard that walks you through project **Initiating** and **Planning**, based on the `pm-initiating` and `pm-planning` skills from [PM Skills for Claude](https://github.com/jlastwood/pmskillsforclaude).

It works with **no AI and no API key**.

## What it covers

- **Initiating:** setup, charter, stakeholders, profile (including contracts), draft risk register and glossary.
- **Planning:** 14 steps in Lite or Full mode, covering approach, scope, requirements, security and design, WBS, estimates, resources, schedule, cost, quality, communications, risk, procurement and change control.
- **Review & export:** a ZIP of Markdown deliverables and a `project.json` you can upload later to resume.

## Optional AI

AI drafts the charter sections and suggests risks. There are three ways to use it:

1. **Claude Code on your computer (Claude Pro or Max, no API key).** Install [Claude Code](https://claude.com/claude-code), sign in once by running `claude`, then start the app locally with:
   ```
   PM_LOCAL_CLAUDE=1 streamlit run app.py --server.address localhost
   ```
   Or on a Mac, double-click `start_local.command`: it installs what is needed, asks you to sign in if your login has expired, and opens the app.

   The buttons call your own `claude` command with no tools, and put the reply into the form. Never set `PM_LOCAL_CLAUDE` on a shared or hosted server.
2. **Your own Anthropic API key**, entered in the sidebar.
3. **Copy and paste** with claude.ai: copy the prompt, then paste the reply back and the app fills the fields. This is the option for the hosted app.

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
- `ai_bridge.py` — calls local Claude Code and parses replies.
- `pm_initiating_app.py` — earlier chat prototype that runs the skill through the API (needs `ANTHROPIC_API_KEY`).
- `pmskills/` — git submodule of the skills repo.

## Licence

[Apache 2.0](LICENSE). You are free to use, change and share this, including commercially, as long as you keep the [NOTICE](NOTICE) and credit **Janet Astwood** with a link to this repo.
