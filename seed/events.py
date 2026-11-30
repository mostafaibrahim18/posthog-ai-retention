"""Event builders. Seeded events use the same names and properties as the live app."""

import random
import uuid
from datetime import datetime

from config import AI_MODEL, INPUT_PRICE_PER_M, OUTPUT_PRICE_PER_M, SEED_RUN_ID

_NAMESPACE = uuid.UUID("6f1c2b7e-3d4a-4e8b-9c1d-2a5f7e9b0c34")


def _event(name, distinct_id, timestamp: datetime, key: str, properties=None, company=None):
    props = {"seed_run_id": SEED_RUN_ID, **(properties or {})}
    return {
        "event": name,
        "distinct_id": distinct_id,
        "timestamp": timestamp,
        # Deterministic UUIDs: the same seed produces the same event IDs.
        "uuid": str(uuid.uuid5(_NAMESPACE, f"{SEED_RUN_ID}:{key}")),
        "properties": props,
        "groups": {"company": company} if company else None,
    }


def signup(user, timestamp):
    return _event(
        "user_signed_up", user["id"], timestamp, f"{user['id']}:signup",
        properties={
            "$set": {"email": user["id"], "persona": user["persona"]},
            "$set_once": {"signed_up_at": timestamp.isoformat()},
        },
        company=user["company"],
    )


def note_created(user, timestamp, n):
    return _event(
        "note_created", user["id"], timestamp, f"{user['id']}:note:{n}",
        properties={"note_length": random.randint(20, 400)},
        company=user["company"],
    )


def ai_generation(user, timestamp, n, first: bool, rng: random.Random):
    # Ranges calibrated against real gpt-5-mini calls from the live app:
    # 22-65 input tokens for short notes, 150-239 output (reasoning included), ~3.4 s.
    input_tokens = rng.randint(25, 400)
    output_tokens = rng.randint(120, 450)
    input_cost = input_tokens * INPUT_PRICE_PER_M / 1_000_000
    output_cost = output_tokens * OUTPUT_PRICE_PER_M / 1_000_000

    properties = {
        "$ai_trace_id": str(uuid.uuid5(_NAMESPACE, f"{user['id']}:trace:{n}")),
        "$ai_model": AI_MODEL,
        "$ai_provider": "openai",
        "$ai_input_tokens": input_tokens,
        "$ai_output_tokens": output_tokens,
        "$ai_input_cost_usd": round(input_cost, 8),
        "$ai_output_cost_usd": round(output_cost, 8),
        "$ai_total_cost_usd": round(input_cost + output_cost, 8),
        "$ai_latency": round(rng.uniform(2.0, 6.0), 3),
        "$ai_http_status": 200,
        # One-shot generation, no conversation: null tells PostHog that's intentional.
        "$ai_session_id": None,
        "feature": "summarize_note",
    }
    if first:
        # A person property for breakdowns. Set once, on the first generation.
        properties["$set"] = {"used_ai_feature": True}
        properties["$set_once"] = {"first_ai_generation_at": timestamp.isoformat()}

    return _event("$ai_generation", user["id"], timestamp, f"{user['id']}:gen:{n}",
                  properties=properties, company=user["company"])


def company_identify(company_id, name, plan, timestamp):
    """What posthog.group_identify sends under the hood, written out so it works on any SDK version."""
    return {
        "event": "$groupidentify",
        "distinct_id": f"$company_{company_id}",
        "timestamp": timestamp,
        "uuid": str(uuid.uuid5(_NAMESPACE, f"{SEED_RUN_ID}:group:{company_id}")),
        "properties": {
            "$group_type": "company",
            "$group_key": company_id,
            "$group_set": {"name": name, "plan": plan},
            "seed_run_id": SEED_RUN_ID,
        },
        "groups": None,
    }