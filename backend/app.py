import os

from dotenv import load_dotenv
from flask import Flask, jsonify, request
from postgrest import APIError
from supabase import Client, create_client

load_dotenv()

app = Flask(__name__)
# Public API: browser clients from any origin may make requests.
@app.after_request
def add_cors_headers(response):
    if request.path.startswith("/api/"):
        response.headers["Access-Control-Allow-Origin"] = "*"
        response.headers["Access-Control-Allow-Methods"] = "GET, POST, OPTIONS"
        response.headers["Access-Control-Allow-Headers"] = "Content-Type"
    return response

supabase_url = os.getenv("SUPABASE_URL")
supabase_key = os.getenv("SUPABASE_PUBLISHABLE_KEY") or os.getenv("SUPABASE_ANON_KEY")
supabase: Client | None = (
    create_client(supabase_url, supabase_key) if supabase_url and supabase_key else None
)


def database():
    """Return the configured Supabase client, or a JSON configuration error."""
    if supabase is None:
        return None, (jsonify({"error": "Supabase is not configured. Set SUPABASE_URL and SUPABASE_PUBLISHABLE_KEY."}), 500)
    return supabase, None


def db_error(error: Exception):
    if isinstance(error, APIError):
        return jsonify({"error": error.message}), 400
    app.logger.exception("Unexpected database error")
    return jsonify({"error": "An unexpected server error occurred."}), 500


@app.get("/")
def index():
    return jsonify({"message": "Events API", "endpoints": [
        "GET /api/events",
        "GET /api/events/<id>",
        "POST /api/registrations",
        "GET /api/me/registrations?user_id=<uuid>",
        "GET /api/events/<id>/registrations?organizer_id=<uuid>",
    ]})


@app.get("/api/events")
def list_events():
    client, error_response = database()
    if error_response:
        return error_response
    try:
        result = client.table("events").select("*").execute()
        return jsonify(result.data), 200
    except Exception as error:
        return db_error(error)


@app.get("/api/events/<event_id>")
def get_event(event_id):
    client, error_response = database()
    if error_response:
        return error_response
    try:
        result = client.table("events").select("*").eq("id", event_id).limit(1).execute()
        if not result.data:
            return jsonify({"error": "Event not found."}), 404
        return jsonify(result.data[0]), 200
    except Exception as error:
        return db_error(error)


@app.post("/api/registrations")
def create_registration():
    client, error_response = database()
    if error_response:
        return error_response
    body = request.get_json(silent=True) or {}
    user_id = body.get("user_id")
    event_id = body.get("event_id")
    if not user_id or not event_id:
        return jsonify({"error": "Both user_id and event_id are required."}), 400

    try:
        event_result = client.table("events").select("id,capacity,status").eq("id", event_id).limit(1).execute()
        if not event_result.data:
            return jsonify({"error": "Event not found."}), 404
        event = event_result.data[0]
        if event.get("status") and event["status"].lower() not in ("open", "active", "published"):
            return jsonify({"error": "This event is not open for registration."}), 409

        existing = (client.table("registrations").select("id")
                    .eq("user_id", user_id).eq("event_id", event_id).limit(1).execute())
        if existing.data:
            return jsonify({"error": "User is already registered for this event."}), 409

        capacity = event.get("capacity")
        if capacity is not None:
            count_result = client.table("registrations").select("id", count="exact").eq("event_id", event_id).execute()
            if (count_result.count or 0) >= capacity:
                return jsonify({"error": "This event is full."}), 409

        result = client.table("registrations").insert({"user_id": user_id, "event_id": event_id}).execute()
        registration = result.data[0] if result.data else {"user_id": user_id, "event_id": event_id}
        return jsonify(registration), 201
    except Exception as error:
        return db_error(error)


@app.get("/api/me/registrations")
def my_registrations():
    client, error_response = database()
    if error_response:
        return error_response
    user_id = request.args.get("user_id")
    if not user_id:
        return jsonify({"error": "user_id query parameter is required."}), 400
    try:
        result = (client.table("registrations").select("*, events(*)")
                  .eq("user_id", user_id).execute())
        return jsonify(result.data), 200
    except Exception as error:
        return db_error(error)


@app.get("/api/events/<event_id>/registrations")
def event_registrations(event_id):
    client, error_response = database()
    if error_response:
        return error_response
    organizer_id = request.args.get("organizer_id")
    if not organizer_id:
        return jsonify({"error": "organizer_id query parameter is required."}), 400
    try:
        event_result = client.table("events").select("id,organizer_id").eq("id", event_id).limit(1).execute()
        if not event_result.data:
            return jsonify({"error": "Event not found."}), 404
        if event_result.data[0].get("organizer_id") != organizer_id:
            return jsonify({"error": "Only the event organizer may view registrations."}), 403
        result = (client.table("registrations").select("*, users(id,email,role)")
                  .eq("event_id", event_id).execute())
        return jsonify(result.data), 200
    except Exception as error:
        return db_error(error)


if __name__ == "__main__":
    app.run(debug=os.getenv("FLASK_DEBUG", "false").lower() == "true")
