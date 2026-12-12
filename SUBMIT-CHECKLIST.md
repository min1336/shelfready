# Last mile — submission checklist

The code, docs, slides, video and form text are done. These are the steps that need the account holder, in order.

## 0. Facts to keep straight

* Event: **Agent Stack 48 — AI Agents & Tools Hackathon** (Lablab).
* Official page: <https://lablab.build/ai-hackathons/agent-stack-48-ai-agents-hackathon>
* Build window: 11 Dec 2026 17:00 CET → **13 Dec 2026 17:00 CET**.
* Submission deadline: **14 Dec 2026 01:00 KST** (13 Dec 16:00 UTC), 5-minute grace period.
* Track: **Track 01 — Specialized AI Agents** (the MCP server also qualifies for Track 02).
* Prizes: overall pool TBA; sponsor awards include Wellknown Build (1 year, $588/team member), Sandcovery $500 credits, Human+Tech $399 ticket, BoxLite $350 credits.

## 1. Enrol (needs the owner's Lablab account)

1. Sign in at <https://lablab.build>.
2. Open the event page and press **Enroll**; complete the profile the form asks for.
3. Wait for approval; the event dashboard is where the submission form appears.
4. If enrolments have closed, contact the organisers through the NativelyAI Labs Discord before the deadline — they are the only ones who can extend a team's submission.

## 2. Publish the repository (public)

```bash
cd contests/lablab-agent-stack-48
git init && git add -A && git commit -m "ShelfReady 1.0 — multi-market food label verifier"
./scripts/publish_github.sh shelfready
```

Then put the repository URL into:

* `submission.md` → "Repository"
* `wellknown/agent-card.json` → `repository`
* `presentation/slides.md` and the deck (slide 1 footer or slide 11)

## 3. Deploy the demo (needed for the "Application URL")

Follow `scripts/deploy.md`. On Render: build `pip install -r requirements.txt`, start `python -m shelfready serve --host 0.0.0.0 --port $PORT`, health check `/api/health`.

Check by hand after deploy:

* `/` renders the Cocoa Oat Bar with EU selected.
* `/?draft=pack` shows the EU draft failing.
* `/?fix=1` shows three candidates and "Apply this recipe and re-verify" works.
* `/?record=1` shows the record JSON and the download link works.
* `/api/health` returns `{"ok": true, ...}`.

Put the URL into `submission.md`, `README.md`, `wellknown/agent-card.json` and slide 1/11.

## 4. Video

`demo/shelfready-demo.mp4` (39 s, 1280×720, H.264) is ready and is generated from real command output. If a live screen recording is preferred, follow `demo/video-script.md`. Upload to YouTube (unlisted) or attach the file, and put the link in the form.

## 5. Slides

`presentation/slides.pdf` — 12 pages, 16:9. Cover image: `presentation/cover.png` (optional field).

## 6. Form fields (copy from `submission.md`)

* Title: **ShelfReady — the verifier your food label passes before a regulator sees it**
* Short description: the first paragraph under "Short description".
* Long description: the whole "Long description" section (Markdown is accepted).
* Track: Specialized AI Agents.
* Tags: `Python`, `MCP`, `Wellknown`, `AI Agents`, `Regulatory Compliance`, `Food Tech`, `Deterministic Verification`, `Open Source`.
* Repository, application URL, video URL, slides.

## 7. Two optional sponsor moves

* **Wellknown**: after deploy, `python scripts/wellknown_submit.py --url <URL> --dry-run`, then without `--dry-run` to create an unverified index record. The index then offers a DNS/well-known-file/repository proof to claim it.
* **Sandcovery**: free credits claim closes **13 Dec 2026 00:00 UTC** (09:00 KST on 13 Dec). If you want them, claim before then; the project does not need them.

## 8. Final check

```bash
python -m unittest discover -s tests     # 48 tests
python -m shelfready demo                # 7 acts
python -m shelfready mcp < /dev/null     # starts and exits cleanly
```

Then submit. Do not submit a form whose demo URL or repository 404s; judges open both first.
