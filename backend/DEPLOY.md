# Deploy the backend (make the sites work for real prospects)

Until this is deployed, the generated sites call `http://127.0.0.1:8000`, which
only exists on your Mac — a prospect opening the link gets dead buttons. Deploying
once gives you a public URL; after that, every site the pipeline builds works
anywhere.

The backend is **one always-on process + a SQLite file on a persistent disk**.
Any host that runs a Docker image or a Python web process works. Railway is the
least friction; a Render path is below.

---

## What you need first

- The repo pushed to GitHub (or the Railway/Render CLI).
- Your **Anthropic API key**.
- Two secrets you generate now (run each in a terminal):

  ```bash
  openssl rand -hex 32   # use for SESSION_SECRET
  openssl rand -hex 32   # use for ADMIN_TOKEN
  ```

Keep the `ADMIN_TOKEN` value — you'll put the *same* value in your local `.env`
so the pipeline can register businesses on the deployed backend.

---

## Option A — Railway (recommended)

1. Go to <https://railway.app> → **New Project** → **Deploy from GitHub repo** (or
   `Empty Project` + `railway up` with the CLI). Point it at this repo and set the
   **root directory** to `backend/` so it uses `backend/Dockerfile`.
2. **Variables** tab — add:
   | Key | Value |
   |-----|-------|
   | `ANTHROPIC_API_KEY` | your key |
   | `SESSION_SECRET` | first `openssl` value |
   | `ADMIN_TOKEN` | second `openssl` value |
   | `PUBLIC_BASE_URL` | your Railway URL (set after step 4, then redeploy) |
   | `DATABASE_PATH` | `/data/backend.db` |
   | `CHAT_MODEL` | `claude-haiku-4-5-20251001` (optional) |
3. **Volumes** — add a volume mounted at **`/data`** so leads survive redeploys.
   (This is important: without it, a redeploy wipes the SQLite database.)
4. Railway builds and gives you a public URL like
   `https://your-app.up.railway.app`. Put that in `PUBLIC_BASE_URL` and redeploy.
5. Verify: open `https://your-app.up.railway.app/healthz` → `{"ok":true}`.

## Option B — Render

1. <https://render.com> → **New** → **Web Service** → connect the repo, root
   directory `backend/`, environment **Docker**.
2. Add the same environment variables as the table above.
3. Add a **Disk** mounted at `/data` (1 GB is plenty) for the SQLite file.
4. Deploy; verify `/healthz`.

## Local Docker (optional sanity check before deploying)

```bash
cd backend
docker build -t ttw-backend .
docker run -p 8000:8000 -v ttw_data:/data \
  -e ANTHROPIC_API_KEY=sk-ant-... \
  -e SESSION_SECRET=$(openssl rand -hex 32) \
  -e ADMIN_TOKEN=devtoken ttw-backend
```

---

## After it's live — point the pipeline at it

In the **repo-root `.env`** (not the backend one), set:

```
BACKEND_URL=https://your-app.up.railway.app
ADMIN_TOKEN=<the same ADMIN_TOKEN you set on the server>
```

Now every run of `python run_pipeline.py` will:
1. build each site with the widget pointing at your live backend, and
2. register the business on that backend (printing its dashboard login).

Host a site (drag `output/sites/<slug>/` onto Netlify Drop) and the form, AI
chat, and booking all work against your deployed backend. Owners log in at
`https://your-app.up.railway.app/dashboard/login`.

---

## Scaling note

SQLite on a persistent volume is fine for your first cohort of customers. When
you outgrow one instance (or want multi-region), move to Postgres: swap the
connection in `db.py` (the SQL is standard) and set a `DATABASE_URL`. Not needed
to launch.
