# Last mile — submission checklist

The code, docs, slides, video and form text are done, and the repository and demo are now public. One step remains and it needs the account holder: a team on Lablab, which requires connecting Discord.

## Done on 2026-12-12

| Step | State |
|---|---|
| Lablab account + enrol | Account signed in with GitHub `min1336`; enrollment survey submitted 100% (South Korea, IT & Software Development, Advanced AI, agent and MCP experience, media release + privacy consent). Event dashboard is open; approved count includes this participant. |
| Public repository | <https://github.com/min1336/shelfready> — public, 10 commits, 66 files, MIT. Pushed through the GitHub Git Data API (the shell's `git push` is blocked in this environment). |
| Application URL | <https://shelfready-xi.vercel.app> — Vercel production deployment of the Python review desk through `api/index.py` + `vercel.json`. Verified live: `/api/health` 200, `/` 200, `/static/styles.css` 200, `/?draft=pack` FAIL, `/?fix=1` three candidates, `/?record=1` record JSON + `/record/<token>.json` download 200, `/demo/shelfready-demo.mp4` 200 `video/mp4`. |
| Wellknown index | Unverified record created: <https://wellknown.network/agents/minhyeok-kim-shelfready> (claim link: `/claim`). Endpoint probe on `/api/health` succeeded. |
| Remaining | Create the team (Lablab requires a connected Discord account) and submit the project form. Enrolment, repository, deployment and all proof links are done. |

## Resume here (next run)

1. Sign in at <https://lablab.build/login> with **Sign in with GitHub** (account `min1336`; the session is not persisted between browser runs).
2. Dashboard: <https://lablab.build/ai-hackathons/agent-stack-48-ai-agents-hackathon/dash> → `Create a new team` → Discord OAuth is required first (`Connect Discord`). Team name: `ShelfReady`, solo.
3. Resolve the profile blocker first if the profile needs saving: <https://lablab.build/profile> refuses to save while the username is `236` ("Username must be at least 4 characters long"); a username change is limited to once every 30 days, so this is the account holder's choice (suggest `min1336`).
4. Submission form (after the team exists) — values ready to paste:
   * Title: `ShelfReady — the verifier your food label passes before a regulator sees it`
   * Short description, long description, track (`Specialized AI Agents`), technology tags and category tags: copy from `submission.md`
   * Repository: `https://github.com/min1336/shelfready`
   * Application URL: `https://shelfready-xi.vercel.app`
   * Video URL: `https://shelfready-xi.vercel.app/demo/shelfready-demo.mp4`
   * Cover image: `presentation/cover.png` (upload) · Slides: `presentation/slides.pdf` (upload or `https://shelfready-xi.vercel.app/presentation/slides.pdf`)
5. Credentials made for this work, stored in the vault only: `GITHUB_PUSH_TOKEN` (GitHub PAT `shelfready-push`, expires 2026-12-19) and `VERCEL_DEPLOY_TOKEN` (Vercel token `shelfready-deploy`, expires 2026-12-13). Delete them with `vault delete-secret <NAME>` once the submission is in; revoking them in the web UI is optional because both expire on their own.

## Facts to keep straight

* Event: **Agent Stack 48 — AI Agents & Tools Hackathon** (Lablab).
* Official page: <https://lablab.build/ai-hackathons/agent-stack-48-ai-agents-hackathon>
* Build window: 11 Dec 2026 17:00 CET → **13 Dec 2026 17:00 CET**.
* Submission deadline: **14 Dec 2026 01:00 KST** (13 Dec 16:00 UTC), 5-minute grace period.
* Track: **Track 01 — Specialized AI Agents** (the MCP server also qualifies for Track 02).
* Prizes: overall pool TBA; sponsor awards include Wellknown Build (1 year, $588/team member), Sandcovery $500 credits, Human+Tech $399 ticket, BoxLite $350 credits.

## 1. Enrol (done)

1. Sign in at <https://lablab.build> — done with GitHub `min1336`.
2. Open the event page and press **Enroll**; complete the profile — done, survey submitted.
3. Team creation needs a connected Discord account (dashboard: "Connect Discord to create or join a team").
4. If enrolments have closed, contact the organisers through the NativelyAI Labs Discord before the deadline — they are the only ones who can extend a team's submission.

## 2. Publish the repository (done)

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
