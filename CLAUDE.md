# Personal-Project_v1

## What this is

The Cross-Disciplinary Translation Engine: a think tank of four AI panelists
(Archivist, Alchemist, Keeper, Cartographer) plus the Loom, who distils. Paige
poses a question, each panelist forms a view alone (with web search), they
argue for two rounds, then the conversation stays open. It is Paige's personal
project and is meant to end up on her own GitHub.

- `panel/<id>/soul.md` is who a panelist is. `panel/<id>/memory.md` is their
  journal, rewritten per case after every exchange and fed back into later
  sessions. `panel/panel.json` holds names, tags and accent colours.
- `panel/source-policy.json` is the list of trusted and rejected sites.
  `panel/lexicon.json` is the Living Lexicon; the Loom adds to it.
- `cases/<id>/` holds one conversation: `case.json`, a readable
  `transcript.md` and any attached files. `cases/_local/` and
  `panel/*/memory.local.md` are for "this machine only" cases and are
  gitignored. Do not move their content into committed files.
- `server/engine.py` runs each voice as a headless `claude -p` call on this
  machine's plan, so there is no API key. Moving to Vercel means replacing
  that one file with an API client.
- `web/` is a plain HTML/CSS/JS single page with no build step. The design
  standard is `docs/original-brief.md` plus Paige's room blueprint: unhurried,
  even-handed, porous, grounded.

## How to run it

    ./run.sh

That is `uv run uvicorn server.app:app --host 0.0.0.0 --port 7105`. It must
bind 0.0.0.0, not 127.0.0.1, or the published URL cannot reach it. There is
no auto-reload: restart it after changing anything in `server/`.
