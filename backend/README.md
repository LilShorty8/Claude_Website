# Lead-capture backend

Turns the generated demo sites from static mockups into a working product: real
contact-form submissions, an AI receptionist chat, online booking, and a per-owner
dashboard — all from **one** multi-tenant service. Each site embeds a
`business_id` and calls this backend; the backend holds the Anthropic key and the
database.

```
Static sites (Netlify/CF)          This backend (one deploy)
  site A ──form/chat/book──┐
  site B ──form/chat/book──┼──►  FastAPI ──► SQLite (businesses, leads, …)
  site C ──form/chat/book──┘        ├──► Claude (receptionist)
                                    ├──► email/SMS notify (optional)
                                    └──► /dashboard (owner logs in)
```

## Run it locally

```bash
cd backend
python3 -m venv .venv && source .venv/bin/activate   # or reuse the repo venv
pip install -r requirements.txt
cp .env.example .env          # add ANTHROPIC_API_KEY (or rely on repo-root .env)
uvicorn main:app --reload
```

- API base: <http://127.0.0.1:8000>
- Dashboard: <http://127.0.0.1:8000/dashboard/login>

## Wire a business

New sites register themselves automatically: when `build_site.py` generates a
site it POSTs to this backend's admin API (`/api/v1/admin/businesses`, protected
by `ADMIN_TOKEN`) at whatever `BACKEND_URL` points to — your local server in dev,
your deployed server in production. It prints the owner's dashboard login the
first time each business is created.

That means the flow just works: **deploy once, set `BACKEND_URL` + `ADMIN_TOKEN`
in the repo-root `.env`, and every `python run_pipeline.py` builds a site AND
registers its business on the live backend.** See [DEPLOY.md](DEPLOY.md).

To register or re-password a business by hand against the **local** DB:

```bash
python seed.py --id <site-folder-slug> --name "Business Name" \
    --phone "(314) 555-1212" --email owner@example.com --password secret
```

## Endpoints

| Method | Path | Purpose |
|-------|------|---------|
| GET  | `/api/v1/config/{id}`    | public business info for the widget |
| POST | `/api/v1/leads`          | contact-form submission → DB + notify |
| POST | `/api/v1/chat`           | one AI-receptionist turn |
| GET  | `/api/v1/bookings/slots` | available appointment slots |
| POST | `/api/v1/bookings`       | request an appointment |
| GET  | `/widget.js`             | the embeddable site widget |
| POST | `/api/v1/admin/businesses` | register/update a business (needs `X-Admin-Token`) |
| —    | `/dashboard/*`           | owner login + leads/bookings/chats |

## Notifications

Leads always print to the server console. To notify for real, set in `.env`:
- **Email:** `RESEND_API_KEY`, `NOTIFY_FROM_EMAIL` (business `email` is the recipient)
- **SMS:** `TWILIO_ACCOUNT_SID`, `TWILIO_AUTH_TOKEN`, `TWILIO_FROM_NUMBER` (texts the business `phone`)

## Point sites at a deployed backend

Set `BACKEND_URL` (repo-root `.env`) before running the pipeline so the injected
widget calls your real server, and set `PUBLIC_BASE_URL` + a strong
`SESSION_SECRET` in the backend's env. Deploy on Railway / Render / Fly.io — it's
one always-on process plus the SQLite file (move to Postgres when you outgrow it).
