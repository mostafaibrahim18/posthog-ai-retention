"""A tiny notes app with one AI feature: "Summarize note".

Server-side events (signup, note_created) and the AI generation all use the
same distinct_id, the user's email, so they land on one person in PostHog.
"""

import os
from datetime import datetime, timezone

from flask import Flask, redirect, render_template, request, session, url_for

from ai import posthog, summarize

app = Flask(__name__)
app.secret_key = os.environ.get("FLASK_SECRET_KEY", "dev-only-change-me")

# In-memory store keeps the demo dependency-free. Restarting the app clears it.
NOTES: dict[str, list[dict]] = {}


def company_for(email: str) -> str:
    """Use the email domain as the company, so teammates share a group."""
    return email.split("@")[-1]


def current_user():
    user_id = session.get("user_id")
    return (user_id, company_for(user_id)) if user_id else (None, None)


@app.get("/")
def index():
    user_id, company_id = current_user()
    return render_template(
        "index.html",
        user_id=user_id,
        company_id=company_id,
        notes=NOTES.get(user_id, []) if user_id else [],
        posthog_token=os.environ["POSTHOG_PROJECT_TOKEN"],
        posthog_host=os.environ.get("POSTHOG_HOST", "https://us.i.posthog.com"),
    )


@app.post("/login")
def login():
    user_id = request.form["email"].strip().lower()
    company_id = company_for(user_id)

    if user_id not in NOTES:
        NOTES[user_id] = []
        posthog.capture(
            event="user_signed_up",
            distinct_id=user_id,
            properties={
                "$set": {"email": user_id},
                "$set_once": {"signed_up_at": datetime.now(timezone.utc).isoformat()},
            },
            groups={"company": company_id},
        )

    session["user_id"] = user_id
    return redirect(url_for("index"))


@app.post("/logout")
def logout():
    session.clear()
    return redirect(url_for("index"))


@app.post("/notes")
def create_note():
    user_id, company_id = current_user()
    if not user_id:
        return redirect(url_for("index"))

    text = request.form["text"].strip()
    if text:
        NOTES[user_id].append({"text": text, "summary": None})
        posthog.capture(
            event="note_created",
            distinct_id=user_id,
            properties={"note_length": len(text.split())},
            groups={"company": company_id},
        )
    return redirect(url_for("index"))


@app.post("/notes/<int:index>/summarize")
def summarize_note(index: int):
    user_id, company_id = current_user()
    notes = NOTES.get(user_id, [])
    if not user_id or index >= len(notes):
        return redirect(url_for("index"))

    notes[index]["summary"] = summarize(notes[index]["text"], user_id=user_id, company_id=company_id)
    return redirect(url_for("index"))


if __name__ == "__main__":
    try:
        app.run(debug=True, port=5000)
    finally:
        posthog.shutdown()  # flush queued events before exit