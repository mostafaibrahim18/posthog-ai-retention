"""The one LLM call in the app, wrapped so every call becomes a $ai_generation event.

The wrapper records model, tokens, latency and cost on its own. The part you
have to get right is identity: posthog_distinct_id must be the same ID the rest
of the product uses for this person, or the generation can't be joined to their
other events and every cohort built on it comes back wrong.
"""

import os
import random
import time
import uuid

from dotenv import load_dotenv
from posthog import Posthog

load_dotenv()

posthog = Posthog(
    os.environ["POSTHOG_PROJECT_TOKEN"],
    host=os.environ.get("POSTHOG_HOST", "https://us.i.posthog.com"),
)

MODEL = os.environ.get("OPENAI_MODEL", "gpt-5-mini")
SYSTEM_PROMPT = "Summarize the user's note in two short sentences."

_openai = None
if os.environ.get("OPENAI_API_KEY"):
    from posthog.ai.openai import OpenAI

    _openai = OpenAI(api_key=os.environ["OPENAI_API_KEY"], posthog_client=posthog)


def summarize(text: str, *, user_id: str, company_id: str) -> str:
    """Summarize a note and emit exactly one $ai_generation event for this user."""
    trace_id = str(uuid.uuid4())

    if _openai is None:
        return _offline_summary(text, user_id=user_id, company_id=company_id, trace_id=trace_id)

    response = _openai.chat.completions.create(
        model=MODEL,
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": text},
        ],
        posthog_distinct_id=user_id,  # joins the generation to the person
        posthog_trace_id=trace_id,
        posthog_groups={"company": company_id},
        # One-shot generation, no conversation: null tells PostHog that's intentional.
        posthog_properties={"feature": "summarize_note", "$ai_session_id": None},
    )
    return response.choices[0].message.content


def _offline_summary(text: str, *, user_id: str, company_id: str, trace_id: str) -> str:
    """No API key: return a canned summary and capture the same event shape by hand.

    This keeps the demo free to run. The event lands in AI observability exactly
    like a wrapped call, so the cohort, funnel and retention steps still work.
    """
    started = time.perf_counter()
    summary = " ".join(text.split()[:20]) + ("..." if len(text.split()) > 20 else "")
    latency = time.perf_counter() - started + random.uniform(0.4, 1.2)

    posthog.capture(
        event="$ai_generation",
        distinct_id=user_id,
        properties={
            "$ai_trace_id": trace_id,
            "$ai_model": "offline-demo",
            "$ai_provider": "offline",
            "$ai_input_tokens": len(text.split()),
            "$ai_output_tokens": len(summary.split()),
            "$ai_latency": round(latency, 3),
            "$ai_http_status": 200,
            "$ai_session_id": None,
            "feature": "summarize_note",
        },
        groups={"company": company_id},
    )
    return summary