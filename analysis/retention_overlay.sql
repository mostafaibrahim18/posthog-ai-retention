-- Fair retention comparison: AI in first week vs no AI in first week.
-- Paste into PostHog's SQL editor and view it as a line chart (x: week_n, y: retention_pct, series: segment).
--
-- Why not seed AI users on their first generation and everyone else on signup?
-- Users who reach the AI feature weeks after signing up have already proven they
-- stick around, so that comparison flatters the AI curve. Here everyone is
-- anchored on signup, only users who signed up after the feature launched are
-- counted, and the segment is decided by first-week behavior alone.

WITH
    launch AS (
        SELECT min(timestamp) AS launched_at
        FROM events
        WHERE event = '$ai_generation'
    ),
    signups AS (
        SELECT person_id, min(timestamp) AS signed_up_at
        FROM events
        WHERE event = 'user_signed_up'
        GROUP BY person_id
    ),
    first_ai AS (
        SELECT person_id, min(timestamp) AS first_ai_at
        FROM events
        WHERE event = '$ai_generation'
        GROUP BY person_id
    ),
    users AS (
        SELECT
            s.person_id AS person_id,
            s.signed_up_at AS signed_up_at,
            if(
                f.first_ai_at >= s.signed_up_at AND f.first_ai_at < s.signed_up_at + INTERVAL 7 DAY,
                'AI in first week',
                'No AI in first week'
            ) AS segment
        FROM signups s
        LEFT JOIN first_ai f ON f.person_id = s.person_id
        CROSS JOIN launch l
        WHERE s.signed_up_at >= l.launched_at
          -- only users old enough to have 6 full weeks of history
          AND s.signed_up_at <= now() - INTERVAL 1 HOUR - INTERVAL 6 WEEK
    ),
    cohort_sizes AS (
        SELECT segment, count() AS cohort_size
        FROM users
        GROUP BY segment
    ),
    activity AS (
        SELECT DISTINCT
            u.person_id AS person_id,
            u.segment AS segment,
            -- exact 7-day windows from signup (dateDiff('day') counts calendar midnights instead)
            intDiv(dateDiff('second', u.signed_up_at, e.timestamp), 604800) AS week_n
        FROM events e
        INNER JOIN users u ON e.person_id = u.person_id
        WHERE e.event = 'note_created'
          AND e.timestamp >= u.signed_up_at
    )
SELECT
    a.segment AS segment,
    a.week_n AS week_n,
    count() AS retained_users,
    any(c.cohort_size) AS cohort_size,
    round(100 * count() / any(c.cohort_size), 1) AS retention_pct
FROM activity a
INNER JOIN cohort_sizes c ON c.segment = a.segment
WHERE a.week_n BETWEEN 0 AND 5
GROUP BY a.segment, a.week_n
ORDER BY a.segment, a.week_n