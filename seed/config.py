"""Knobs for the backdated history. Change these, not the generator code."""

import os
from datetime import datetime, timedelta, timezone

from dotenv import load_dotenv

load_dotenv()

POSTHOG_PROJECT_TOKEN = os.environ.get("POSTHOG_PROJECT_TOKEN", "")
POSTHOG_HOST = os.environ.get("POSTHOG_HOST", "https://us.i.posthog.com")

# Same seed, same users, same events. Change it to get a different sample.
RANDOM_SEED = 42

# Tagged on every seeded event so you can filter seeded data from live data.
SEED_RUN_ID = "seed-v1"

# Enough users that weekly retention buckets aren't dominated by noise.
N_USERS = 2500
N_COMPANIES = 150

# 12 weeks of history. The AI feature ships at the start of week 3, so some
# users signed up before it existed. That's what makes the naive comparison
# biased, and it's the situation most real teams are in.
WEEKS = 12
AI_LAUNCH_WEEK = 3

# Weeks of retention to measure in the fair comparison. Only users who signed
# up early enough to have this many full weeks are counted.
RETENTION_WEEKS = 5

# History runs up to an hour ago, so charts don't end on an empty day.
END = datetime.now(timezone.utc).replace(minute=0, second=0, microsecond=0) - timedelta(hours=1)
START = END - timedelta(weeks=WEEKS)
AI_LAUNCH = START + timedelta(weeks=AI_LAUNCH_WEEK)

# Share of users per behavior. Must add up to 1.
PERSONA_MIX = {
    "non_ai_regular": 0.33,
    "casual_churner": 0.25,
    "ai_tryer": 0.30,
    "ai_adopter": 0.12,
}

# Same variable the app reads, so live and seeded generations report one model.
AI_MODEL = os.environ.get("OPENAI_MODEL", "gpt-5-mini")
# USD per 1M tokens, used to fill cost properties on seeded generations.
# Check the provider's current pricing before quoting these anywhere.
INPUT_PRICE_PER_M = 0.25
OUTPUT_PRICE_PER_M = 2.00