"""Seed a backdated history into PostHog.

    python seed.py --dry-run   # build events, print counts and a retention preview, send nothing
    python seed.py             # send everything to PostHog

Retention needs weeks of history, and nobody wants to wait twelve weeks to write
a tutorial. historical_migration=True tells PostHog these are past events, so
they're ingested with their original timestamps.

Run it once per project. A second run on a later day shifts every timestamp and
creates duplicates.
"""

import argparse
import random
from collections import Counter, defaultdict
from datetime import timedelta

import config
import events
from personas import PERSONAS

WEEK = timedelta(weeks=1)


def random_time(rng, start, end):
    return start + (end - start) * rng.random()


def build(rng: random.Random):
    companies = [f"company-{i:03d}.example" for i in range(config.N_COMPANIES)]
    names, weights = zip(*config.PERSONA_MIX.items())
    out = [
        events.company_identify(c, f"Company {i:03d}", rng.choice(["free", "team", "enterprise"]), config.START)
        for i, c in enumerate(companies)
    ]
    users = []

    for i in range(config.N_USERS):
        signed_up_at = random_time(rng, config.START, config.END - timedelta(days=1))
        user = {
            "id": f"user-{i:04d}@{rng.choice(companies)}",
            "persona": rng.choices(names, weights)[0],
            "signed_up_at": signed_up_at,
            "first_ai_at": None,
            "active_weeks": set(),
        }
        user["company"] = user["id"].split("@")[1]
        persona = PERSONAS[user["persona"]]
        users.append(user)

        out.append(events.signup(user, signed_up_at))
        note_n = gen_n = 0
        week = 0
        while signed_up_at + week * WEEK < config.END:
            week_start = signed_up_at + week * WEEK
            week_end = min(week_start + WEEK, config.END)
            if rng.random() < persona.active_chance(week):
                user["active_weeks"].add(week)
                # The signup week always gets a note right after signup.
                lo = signed_up_at + timedelta(minutes=2) if week == 0 else week_start
                for _ in range(rng.randint(*persona.notes_per_active_week)):
                    out.append(events.note_created(user, random_time(rng, lo, week_end), note_n))
                    note_n += 1

                ai_start = max(week_start, config.AI_LAUNCH)
                if persona.uses_ai and ai_start < week_end:
                    if user["first_ai_at"] is None:
                        count = rng.randint(*persona.first_ai_week_generations)
                    elif rng.random() < persona.ai_repeat_chance:
                        count = rng.randint(*persona.ai_generations_per_week)
                    else:
                        count = 0
                    times = sorted(random_time(rng, ai_start, week_end) for _ in range(count))
                    for t in times:
                        first = user["first_ai_at"] is None
                        if first:
                            user["first_ai_at"] = t
                        out.append(events.ai_generation(user, t, gen_n, first, rng))
                        gen_n += 1
            week += 1

    return users, out


def preview(users):
    """Compute both comparisons locally, so you can see the bias before sending anything."""
    n = config.RETENTION_WEEKS
    cutoff = config.END - (n + 1) * WEEK

    # Naive: AI users anchored on first generation, everyone else on signup.
    # Week numbers here are relative to the anchor, using each user's activity weeks.
    naive = defaultdict(lambda: [0] * (n + 1))
    naive_size = Counter()
    for u in users:
        if u["first_ai_at"] and u["first_ai_at"] <= cutoff:
            offset = int((u["first_ai_at"] - u["signed_up_at"]) / WEEK)
            seg = "AI users (anchored on first generation)"
            naive_size[seg] += 1
            for w in range(n + 1):
                if (offset + w) in u["active_weeks"]:
                    naive[seg][w] += 1
        elif not u["first_ai_at"] and u["signed_up_at"] <= cutoff:
            seg = "Everyone else (anchored on signup)"
            naive_size[seg] += 1
            for w in range(n + 1):
                if w in u["active_weeks"]:
                    naive[seg][w] += 1

    # Fair: only users who signed up after launch, everyone anchored on signup,
    # split by whether they used AI in their first week.
    fair = defaultdict(lambda: [0] * (n + 1))
    fair_size = Counter()
    for u in users:
        if not (config.AI_LAUNCH <= u["signed_up_at"] <= cutoff):
            continue
        early_ai = u["first_ai_at"] is not None and u["first_ai_at"] < u["signed_up_at"] + WEEK
        seg = "AI in first week" if early_ai else "No AI in first week"
        fair_size[seg] += 1
        for w in range(n + 1):
            if w in u["active_weeks"]:
                fair[seg][w] += 1

    for title, table, sizes in (("Naive comparison", naive, naive_size), ("Fair comparison", fair, fair_size)):
        print(f"\n{title}")
        print(f"  {'segment':45} {'n':>5}  " + "  ".join(f"wk{w:<3}" for w in range(n + 1)))
        for seg in sorted(table):
            pct = "  ".join(f"{100 * c / sizes[seg]:4.0f}%" for c in table[seg])
            print(f"  {seg:45} {sizes[seg]:>5}  {pct}")


def send(out):
    from posthog import Posthog

    if not config.POSTHOG_PROJECT_TOKEN:
        raise SystemExit("POSTHOG_PROJECT_TOKEN is not set. Copy .env.example to .env and fill it in.")

    client = Posthog(config.POSTHOG_PROJECT_TOKEN, host=config.POSTHOG_HOST, historical_migration=True)
    for i, e in enumerate(sorted(out, key=lambda e: e["timestamp"]), 1):
        kwargs = dict(event=e["event"], distinct_id=e["distinct_id"], properties=e["properties"],
                      timestamp=e["timestamp"], uuid=e["uuid"])
        if e["groups"]:
            kwargs["groups"] = e["groups"]
        client.capture(**kwargs)
        if i % 5000 == 0:
            print(f"  queued {i:,} / {len(out):,}")
    client.flush()
    client.shutdown()


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--dry-run", action="store_true", help="build and preview, send nothing")
    args = parser.parse_args()

    rng = random.Random(config.RANDOM_SEED)
    random.seed(config.RANDOM_SEED)
    users, out = build(rng)

    counts = Counter(e["event"] for e in out)
    print(f"History: {config.START:%Y-%m-%d} to {config.END:%Y-%m-%d}, AI feature launched {config.AI_LAUNCH:%Y-%m-%d}")
    print(f"Users: {len(users):,}  " + ", ".join(f"{k}: {v}" for k, v in Counter(u['persona'] for u in users).items()))
    print("Events: " + ", ".join(f"{k}: {v:,}" for k, v in counts.items()) + f"  (total {len(out):,})")
    preview(users)

    if args.dry_run:
        print("\nDry run: nothing sent.")
        return
    print("\nSending to PostHog...")
    send(out)
    print("Done. Events can take a few minutes to show up.")


if __name__ == "__main__":
    main()