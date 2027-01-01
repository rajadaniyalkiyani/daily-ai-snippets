# Daily AI Snippets

An **automated daily AI knowledge base**: once a day, a GitHub Actions workflow asks an LLM for a
code snippet on the next topic of a curriculum you define, **runs the snippet's own tests**, and
commits it only if they pass. No server, no local machine, and with a free Groq key, no cost.

> **Transparency:** every file is AI-generated and says so in its header. Commits are made by
> `daily-snippet-bot` with `(AI-generated)` in the message. This project does not hide automation.

## Contents of the knowledge base

<!-- SNIPPET-INDEX:START -->
### dsa-python (3 snippets)

| Date | Topic | Snippet |
|---|---|---|
| 2027-01-01 | reverse-a-linked-list | [Reverse a Singly Linked List (Iterative)](snippets/dsa-python/2027-01-01-reverse-a-singly-linked-list-iterative.py) |
| 2026-12-31 | two-sum-with-hash-map | [Two Sum with Hash Map – Return Pair with Smallest First Index](snippets/dsa-python/2026-12-31-two-sum-with-hash-map-return-pair-with-smallest-first-index.py) |
| 2026-12-31 | valid-parentheses-with-stack | [Valid Parentheses Using a Stack](snippets/dsa-python/2026-12-31-valid-parentheses-using-a-stack.py) |
<!-- SNIPPET-INDEX:END -->

---

## Quick start (about 5 minutes)

1. Click **Use this template** → create your own (public or private) repo.
2. Get a free API key at <https://console.groq.com/keys> (no credit card).
3. In your repo: **Settings → Secrets and variables → Actions → New repository secret**
   - `LLM_API_KEY` = your Groq key
4. Open the **Actions** tab, click **"I understand my workflows, enable them"**.
5. Edit `curriculum.yaml` (dates, topics), then **Actions → Daily AI Snippet → Run workflow**
   to test. A manual run generates a snippet immediately.

After that it runs on its own.

## How a run works

```
cron (hourly) → schedule gate → inactivity check → pick track/topic
   → (preflight target repo) → LLM → validate by RUNNING the tests
   → retry with the error fed back (max 3) → save/publish → update history + README → commit
```

| Step | What happens |
|---|---|
| **Scheduling** | The workflow starts hourly, but `schedule_gate.py` lets only one run per day proceed, at a hash-derived hour inside `window_start_hour…window_end_hour` (UTC). A delayed or missed run is caught up later. This spreads load and avoids GitHub's busy top-of-hour; it is not meant to disguise anything. |
| **Inactivity pause** | If no *human* commit landed in `inactivity_days`, the agent opens an issue and stops. Bot commits don't count. Resume by committing any change or running the workflow manually. |
| **Track selection** | First track whose dates include today and that has unused topics. None → an issue is opened once. |
| **Validation** | Python: syntax + must contain `assert` + run with 10s timeout. JavaScript: `node --check` + must contain assertions + run. Failing code is never committed. |
| **Failures** | If 3 attempts fail, nothing is committed except a failure counter. After 2 failed days a topic is skipped. API/auth errors fail the run visibly so you can fix them. |

## Configuration (`curriculum.yaml`)

| Field | Meaning |
|---|---|
| `name` | Unique id: lowercase letters, digits, dashes |
| `language` | `python` or `javascript` |
| `folder` | Output folder (`snippets/<folder>/` here, or `<folder>/` in the target repo) |
| `start`, `end` | Dates (UTC) the track is active |
| `topics` | Ordered list; one per day |
| `style` | Free-text guidance for the model |
| `target_repo` | Optional `owner/repo` to publish into instead of this repo |
| `target_branch` | Optional, default `main` |

The file is validated on every run; mistakes are reported in an issue with the exact problem.

## Publishing to a different repo (optional)

The built-in token cannot write to other repos, so you need a **fine-grained** personal access token:

1. GitHub → Settings → Developer settings → Fine-grained tokens → **Generate new token**
2. Repository access: **Only select repositories** → pick the target repo only
3. Permissions: **Contents → Read and write** (nothing else)
4. Save it as the secret `MY_GITHUB_TOKEN`, then set `target_repo` on a track.

Avoid classic tokens with the `repo` scope: a leak would expose all your repos. Tokens expire; when
that happens the agent opens an issue explaining the 401/403.

## Using another LLM provider

Any OpenAI-compatible API works. Set repository **variables** (Settings → Secrets and variables →
Actions → Variables): `LLM_BASE_URL` and `LLM_MODEL`, and put that provider's key in `LLM_API_KEY`.

**Free-tier notes:** Groq's free tier has rate limits per model and organization, and model names get
retired. One snippet a day is tiny, but if a run fails with "model not found", check
<https://console.groq.com/docs/models> and update the `LLM_MODEL` variable.

## Cost

Free with a free Groq key. With paid providers expect well under a cent per day (`MAX_TOKENS` caps output at 1500).
Hourly runs that have nothing to do exit in seconds; public repos get free Actions minutes.

## Security notes

- Secrets are only exposed to the "Run agent" step. Workflows trigger on `schedule` and
  `workflow_dispatch` only, never on pull requests, so forks cannot read your secrets.
- Generated code is **executed** to validate it, in a temp directory, with a scrubbed environment
  (no tokens or keys) and a 10-second timeout. It is not a full sandbox: network access isn't blocked.
  Run this only on GitHub-hosted runners, never on a machine with sensitive data.
- Never commit keys. Secrets live only in GitHub Settings.

## Known limitations

- Scheduled workflows can run late, and GitHub may disable them in repos with no activity for 60
  days. Commits by the bot may not count as activity, so check the Actions tab now and then. If
  disabled, re-enable it or push any commit.
- Small free models make mistakes. Tests catch crashes and wrong asserts, but not wrong *explanations*:
  skim what gets published.
- Commits are authored by `daily-snippet-bot`, so they may not appear on your personal contribution graph.
  That is intentional. Change the identity in `daily.yml` if you want a different one.

## Local development

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python -m unittest discover -s tests        # no API key needed

export LLM_API_KEY=gsk_...                  # real run
FORCE=1 AGENT_TODAY=2026-12-07 python -m agent.main
```

`FORCE=1` skips the schedule gate and inactivity check. `AGENT_TODAY` simulates a date.

## Project layout

```
.github/workflows/daily.yml   hourly trigger + commit step
agent/main.py                 orchestrates one run
agent/config.py               loads + validates curriculum.yaml
agent/schedule_gate.py        once-per-day timing logic
agent/generator.py            prompt, LLM call, response parser
agent/validator.py            per-language syntax check + test execution
agent/publisher.py            push to another repo (PyGithub)
agent/notifier.py             opens issues once
agent/activity.py             human-activity check
agent/indexer.py              rebuilds the index above
agent/history.py              progress tracking
curriculum.yaml               what to generate (edit this)
data/history.json             what has been generated
snippets/                     the knowledge base
tests/                        unit + end-to-end tests (LLM mocked)
```

## License

MIT. Snippets are AI-generated; review before relying on them in production code.
