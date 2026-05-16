# AI D2C War Room

An agent-first operational intelligence MVP for D2C founders. The product is centered on a Daily War Room Brief: what changed, why it matters, what to do next, and which source rows prove it.

## Architecture Summary

- FastAPI backend with PostgreSQL, SQLAlchemy async models, Alembic migrations, and Pydantic schemas.
- Connector seams for Shopify Admin GraphQL, Meta Marketing Insights, and Zendesk Support incremental export.
- Replay Dataset Mode replays captured raw provider payloads through the same raw storage, normalization, provenance, analytics, and agent path.
- The Executive Ops Agent runs five detectors, ranks findings with an operational priority score, and writes anomalies, recommendations, citations, and evidence graphs.
- Ask War Room uses Gemini, to chat with the data and is secondary to the autonomous brief.

## Why These Connectors

Shopify, Meta Ads, and Zendesk are the minimum useful D2C operating triangle: orders/refunds, acquisition spend, and customer complaints. Cross-source reasoning across those three tells a better story than any single analytics export. The app can connect live APIs, but the demo path uses replayed raw payloads so interviews are not hostage to provider permissions, rate limits, empty stores, or boring data.

## Schema Shape

The schema intentionally does not mirror provider APIs. It normalizes into operational concepts: orders, refunds, products, campaigns, ad spend, support tickets, anomalies, recommendations, and metric query runs.

Every normalized row has:

- `merchant_id`
- `source`
- `source_record_id`
- `ingestion_timestamp`
- `raw_payload_id`
- `provenance`

Raw provider payloads are kept immutable-ish in `raw_payloads`. Normalized tables are optimized for tenant-scoped operational queries. Recommendations carry `operational_priority_score`, `confidence`, `signal_freshness`, `why_this_matters`, `recommended_next_investigation`, and an `evidence_graph`.

## Citation Enforcement

Numerical claims are only allowed if they come from tool results. Metric tools persist `metric_query_runs` with cited normalized rows and raw payload ids. Ask War Room validates generated numbers before returning an answer. If Gemini introduces an unsupported number, the response fails safely instead of being shown as fact.

The evidence graph is the demo-friendly provenance chain:

`Recommendation -> Anomaly -> Metric Query -> Normalized Rows -> Raw Provider Payloads`

## Agent Reasoning

`ExecutiveOpsAgent` is rule-based because the valuable behavior is reliable operational prioritization, not free-form agent theatrics. It runs five detectors:

- Refund spike.
- Poor ROAS campaign.
- Support ticket surge.
- Falling AOV.
- High CAC.

Each detector emits severity, confidence, freshness, impact estimate, citations, a recommended action, and a recommended next investigation. The priority score combines impact, confidence, urgency, and evidence count.

## Running Locally

```bash
cp .env.example .env
docker compose up --build
```

Then load the deterministic replay dataset and generate the brief:

```bash
curl -X POST "http://localhost:8000/api/replay/run?merchant_id=demo-merchant"
open http://localhost:8000
```

For live sync, fill in `.env` credentials and call:

```bash
curl -X POST "http://localhost:8000/api/sync/all?merchant_id=demo-merchant"
curl -X POST "http://localhost:8000/api/agents/executive-ops/run?merchant_id=demo-merchant"
```

Ask War Room requires Gemini Vertex AI service account settings:

- `GOOGLE_APPLICATION_CREDENTIALS`
- `GEMINI_PROJECT_ID`
- `GEMINI_LOCATION`
- `GEMINI_MODEL`

## Failure Modes

- Live APIs can fail because of auth, app review, scopes, rate limits, or empty data.
- Replay mode proves the product path but does not prove provider credentials.
- Zendesk topic/SKU extraction is intentionally simple and should become classifier-backed.
- Meta purchase/CAC calculations depend on action naming and attribution configuration.
- The citation validator catches unsupported numbers, but it is conservative and may reject phrasing that rounds or reformats values.

## What Breaks First At 10k Merchants

The first bottleneck is sync scheduling and provider rate limits, not FastAPI. Meta Insights calls will dominate API time and cost. PostgreSQL write volume grows from raw payload preservation plus metric query logs. Agent runs become expensive if every merchant is evaluated frequently without change detection.

Mitigations:

- Queue sync jobs by merchant/source with rate-limit-aware workers.
- Partition sync windows and store durable cursors.
- Materialize daily metric tables for agent reads.
- Add provenance indexes and archive old raw payloads to object storage.
- Cache brief snapshots and rerun detectors only when fresh source data arrives.
- Add read replicas before moving normalized operational data out of Postgres.

## Tradeoffs

I kept the infrastructure intentionally shallow for this version: no Celery, no Redis, no warehouse, and no complex orchestration. The core risk in this product is not whether a queue can be added later; it is whether the system can produce useful operational judgment and prove where every number came from. Replay mode exists because an insight product needs reliable incidents to investigate, while still exercising the same ingestion, normalization, provenance, and agent path as live data.
