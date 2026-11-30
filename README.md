# Measure whether your AI feature improves retention, with PostHog

This repo goes with the tutorial *How to measure whether your AI feature improves retention*.

It contains a small Flask notes app with one AI feature, a **Summarize note** button. The app is instrumented with PostHog AI Observability, Product Analytics, and Session Replay. A seed script backfills 12 weeks of history so the retention curve has data to show, and a SQL query checks the result for bias.

The question it answers: **do people who use the AI feature stay longer than people who don't?**

![Without vs. with PostHog](assets/without-vs-with-posthog.png)

## How it works

The browser, the Flask server, the wrapped LLM client, and the seed script all send events to one PostHog events table. They all use the same `distinct_id`, so a model call lands on the same person as their signup and notes.

![Architecture](assets/architecture.png)

The one line that matters most is `posthog_distinct_id=user_id` in [`app/ai.py`](app/ai.py). Without it, PostHog assigns a fallback ID and the generation lands on a different person. Nothing errors, but your cohorts come back wrong.

## Project structure

```
posthog-ai-retention/
├── app/
│   ├── ai.py                    # LLM call wrapped with PostHog; offline fallback without a key
│   ├── main.py                  # Flask app: user_signed_up and note_created events
│   └── templates/
│       └── index.html           # posthog-js: pageviews, identify (once), Session Replay
├── seed/
│   ├── config.py                # users, weeks, launch week, persona mix, model pricing
│   ├── personas.py              # four behavior profiles that shape the data
│   ├── events.py                # event builders, calibrated to real gpt-5-mini calls
│   └── seed.py                  # builds and sends backdated events (--dry-run to preview)
├── analysis/
│   └── retention_overlay.sql    # fair AI vs. non-AI retention check for the SQL editor
├── assets/                      # diagrams shown in this README
├── .env.example                 # copy to .env and fill in your keys
├── .gitignore
├── requirements.txt
└── README.md
```

## Setup

Everything runs on PostHog's [free plan](https://posthog.com/pricing), and you don't need a credit card.

```bash
python -m venv venv
source venv/bin/activate        # Windows: venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env            # Windows: copy .env.example .env
```

In `.env`, set:

| Variable | Required | Notes |
| --- | --- | --- |
| `POSTHOG_PROJECT_TOKEN` | Yes | **Project settings** > **Project token** |
| `POSTHOG_HOST` | Yes | `https://us.i.posthog.com` (US Cloud) or `https://eu.i.posthog.com` (EU Cloud) |
| `OPENAI_API_KEY` | No | Without it, the app captures the same `$ai_generation` event offline |
| `OPENAI_MODEL` | No | Defaults to `gpt-5-mini` |
| `FLASK_SECRET_KEY` | No | Any random string, used to sign the login session |

You don't need OpenAI. PostHog's wrapper works the same way for Anthropic, Gemini, Bedrock, LangChain, the Vercel AI SDK, and [other providers](https://posthog.com/docs/ai-observability/installation).

## 1. Seed the history

Retention needs weeks of data. The seed script writes 12 weeks of backdated events for 2,500 simulated users, and the AI feature launches in week 3.

![What the seed script generates](assets/seed-data.png)

Preview first. This builds every event, prints the counts and a local retention preview, and sends nothing:

```bash
cd seed
python seed.py --dry-run
```

Then send it:

```bash
python seed.py
```

Events are sent with `historical_migration=True`, which [isn't charged standard ingestion fees](https://posthog.com/docs/migrate). Run the script once per project. If you run it again on a later day, every timestamp shifts and you get duplicates.

## 2. Run the app

```bash
cd app
python main.py
```

Open http://localhost:5000, sign in with any email, write a note, and click **Summarize note**. Within a minute, the generation shows up in **AI observability** > **Generations**, and on the same person in **Activity**.

To record sessions, turn on recording in **Project settings** > **Session Replay**, then reload the app.

## 3. Build the analysis in PostHog

![Analysis pipeline](assets/analysis-pipeline.png)

1. **Cohorts** (**People** > **Cohorts**):
   - **AI users**: completed `$ai_generation` in the last 90 days.
   - **Non-AI users**: completed `user_signed_up` and did not complete `$ai_generation`, both in the last 90 days.
2. **Habit funnel**: `$ai_generation` three times, with a 7-day conversion window.
3. **Retention insight**:
   - Start event: `user_signed_up`, first ever occurrence.
   - Return event: `note_created`.
   - Weekly, for 5 weeks.
   - Broken down by the two cohorts.
   - Date range starting on the day the feature launched.
4. **Fair check**: paste [`analysis/retention_overlay.sql`](analysis/retention_overlay.sql) into the SQL editor.

### Why the SQL check exists

If an AI user's clock starts at their first generation, the curve hides the weeks they had already stayed. The UI chart starts everyone at signup, but it still counts anyone who *ever* used the feature as an AI user. The SQL query fixes that by putting a user in the AI group only if they used the feature in their first seven days after signup. It also counts only post-launch signups with five full weeks of history.

![Where to start the clock](assets/start-the-clock.png)

## About the data

The seeded data is simulated. The four profiles in [`seed/personas.py`](seed/personas.py) decide the shape of every chart, so the curves show how the method works, not a finding about AI features. If you change the profiles, the curves change with them. The single-generation screenshots in the tutorial come from real `gpt-5-mini` calls.

The comparison shows correlation, not causation. People who try a new feature may already be your most engaged users. To show cause, put the feature behind a feature flag and run it as an [experiment](https://posthog.com/docs/experiments).

[Group Analytics](https://posthog.com/docs/product-analytics/group-analytics) needs a paid plan. The seed already sends `company` groups, so the data is ready if you upgrade.

## Further reading

- [How to set up OpenAI observability](https://posthog.com/tutorials/openai-observability)
- [How to discover features that drive user retention](https://posthog.com/tutorials/feature-retention)
- [Product metrics to track for LLM apps](https://posthog.com/product-engineers/llm-product-metrics)