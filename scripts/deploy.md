# Deploying the demo

The web app is a stdlib `http.server` with no state beyond an in-memory record store, so it runs anywhere Python 3.10+ runs. Two routes, both one step after the repository is public.

## A. Render (free tier, no card)

1. Push the repository to GitHub.
2. In Render: **New → Web Service → connect the repository**.
3. Settings:
   * Environment: **Python 3**
   * Build command: `pip install -r requirements.txt`
   * Start command: `python -m shelfready serve --host 0.0.0.0 --port $PORT`
   * Health check path: `/api/health`
4. Deploy, then put the URL in `submission.md`, `wellknown/agent-card.json` and `presentation/slides.md`.

`requirements.txt` is empty on purpose (no runtime dependencies). The file exists so platforms that insist on one are happy.

## B. Docker anywhere (Fly.io, Railway, BoxLite, a VPS)

```bash
docker build -t shelfready .
docker run -p 8000:8000 shelfready
```

The `Dockerfile` is three lines of instructions and runs the same command.

## After deployment

* Set `WELLKNOWN_API_KEY` if you have one (raises the anonymous index quota from 30 to 120 requests/minute). Leave it unset and discovery still works.
* Keep `SHELFREADY_OFFLINE` unset so `discover_capability` can reach the index; set it to `1` for a fully air-gapped demo.
* Issue a record once and keep the JSON: it pins the rule packs that produced it.
* Then announce the demo to Wellknown:

```bash
python scripts/wellknown_submit.py --url https://<your-deployment> --dry-run   # inspect the card
python scripts/wellknown_submit.py --url https://<your-deployment>
```

An index record is unverified until the DNS or repository proof is published; the submission response says which proof is expected.
