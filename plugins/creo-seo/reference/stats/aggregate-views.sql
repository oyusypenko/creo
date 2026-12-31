-- Reference: aggregate views behind a dedicated read-only role (PostgreSQL).
-- Replace every {{placeholder}} with the product's own names. Nothing here is
-- applied by the engine; it ships as an ordinary migration in the product.
--
-- Why views and a role: the reader may select only aggregates. A read-only
-- session setting is not a control (a client can change it); privileges are.

CREATE SCHEMA IF NOT EXISTS growth_stats;

-- One row per session, already classified. Build session_touch from your own
-- session table, then wrap the generated classifier.sql around it.
CREATE VIEW growth_stats.session_touch AS
SELECT
  s.{{session_id}}                     AS id,
  s.{{referrer_host}}                  AS referrer_host,
  s.{{utm_source}}                     AS utm_source,
  s.{{utm_medium}}                     AS utm_medium,
  s.{{click_id_name}}                  AS click_id,      -- parameter name, never its value
  CASE WHEN s.{{is_internal_or_bot}} THEN 1 ELSE 0 END AS is_test,
  CASE WHEN s.{{referrer_host}} IN ({{own_hosts}}) THEN 1 ELSE 0 END AS is_own_referrer
FROM {{sessions_table}} AS s;

-- CREATE VIEW growth_stats.session_channel AS
--   <paste classifier.sql, reading from growth_stats.session_touch>;

-- The funnel by week and channel. Steps after sign-up are cohort counts: the
-- accounts whose sign-up fell in the week and that reached the step since.
CREATE VIEW growth_stats.funnel_raw AS
WITH traffic AS (
  SELECT date_trunc('week', s.{{started_at}} AT TIME ZONE 'UTC')::date AS period,
         c.channel,
         count(*) AS sessions,
         count(*) FILTER (WHERE s.{{is_engaged}}) AS engaged_sessions,
         count(DISTINCT s.{{visitor_id}}) AS visitors
  FROM {{sessions_table}} AS s
  JOIN growth_stats.session_channel AS c ON c.id = s.{{session_id}}
  WHERE c.channel <> 'test'
  GROUP BY 1, 2
),
cohort AS (
  SELECT date_trunc('week', a.{{signed_up_at}} AT TIME ZONE 'UTC')::date AS period,
         coalesce(a.{{first_touch_channel}}, 'unknown') AS channel,
         count(*) AS signup,
         count(*) FILTER (WHERE a.{{activated_at}} IS NOT NULL) AS activation,
         count(*) FILTER (WHERE EXISTS (
           SELECT 1 FROM {{payments_table}} AS p
           WHERE p.{{payment_account_id}} = a.{{account_id}} AND p.{{is_live_mode}})) AS paid
  FROM {{accounts_table}} AS a
  WHERE NOT a.{{is_test_account}}
  GROUP BY 1, 2
)
SELECT period, channel,
       coalesce(t.sessions, 0) AS sessions,
       coalesce(t.engaged_sessions, 0) AS engaged_sessions,
       coalesce(t.visitors, 0) AS visitors,
       coalesce(c.signup, 0) AS signup,
       coalesce(c.activation, 0) AS activation,
       coalesce(c.paid, 0) AS paid
FROM traffic AS t FULL JOIN cohort AS c USING (period, channel);

-- Suppression inside the database, so small cells never leave it. 0 stays 0,
-- NULL stays NULL, 1 to 4 become -1, which the API renders as "suppressed".
-- Where only one cell of a week and metric is hidden, the next smallest is
-- hidden too, so that a total does not reveal it.
CREATE VIEW growth_stats.funnel_week AS
WITH cells AS (
  SELECT f.period, f.channel, m.metric, m.n
  FROM growth_stats.funnel_raw AS f
  CROSS JOIN LATERAL (VALUES
    ('sessions', f.sessions), ('engaged_sessions', f.engaged_sessions), ('visitors', f.visitors),
    ('signup', f.signup), ('activation', f.activation), ('paid', f.paid)) AS m (metric, n)
),
ranked AS (
  SELECT cells.*,
    count(*) FILTER (WHERE n BETWEEN 1 AND 4) OVER (PARTITION BY period, metric) AS hidden,
    row_number() OVER (PARTITION BY period, metric ORDER BY (n >= 5) DESC, n) AS position
  FROM cells
),
safe AS (
  SELECT period, channel, metric,
    CASE WHEN n BETWEEN 1 AND 4 THEN -1
         WHEN hidden = 1 AND position = 1 AND n >= 5 THEN -1
         ELSE n END AS n
  FROM ranked
)
SELECT period, channel,
  max(n) FILTER (WHERE metric = 'sessions') AS sessions,
  max(n) FILTER (WHERE metric = 'engaged_sessions') AS engaged_sessions,
  max(n) FILTER (WHERE metric = 'visitors') AS visitors,
  max(n) FILTER (WHERE metric = 'signup') AS signup,
  max(n) FILTER (WHERE metric = 'activation') AS activation,
  max(n) FILTER (WHERE metric = 'paid') AS paid
FROM safe
GROUP BY period, channel;

CREATE ROLE growth_stats_reader LOGIN;          -- set its password outside version control
ALTER ROLE growth_stats_reader SET statement_timeout = '10s';
REVOKE ALL ON SCHEMA public FROM growth_stats_reader;
GRANT USAGE ON SCHEMA growth_stats TO growth_stats_reader;
-- Only the suppressed views. No base table, and not the *_raw or touch views.
GRANT SELECT ON growth_stats.funnel_week TO growth_stats_reader;
-- Views run with their owner's rights, so they bypass the reader's (and any
-- row-level) restrictions: give them a minimal owner and keep the schema out of
-- any auto-generated public API.
