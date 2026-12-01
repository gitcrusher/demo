# Events API

## Deploy on Render

Create a **Python Web Service** from this repository and set **Root Directory** to `backend`.

- Build command: `pip install -r requirements.txt`
- Start command: `gunicorn app:app`
- Health check path: `/`

In the Render service's environment settings, add:

- `SUPABASE_URL`
- `SUPABASE_PUBLISHABLE_KEY` (or `SUPABASE_ANON_KEY`)

Do not upload `.env` or put its values in source control. The `.gitignore` excludes it; configure the values in Render instead.

The service exposes `GET /` as a health check and the API routes listed in its JSON response.
