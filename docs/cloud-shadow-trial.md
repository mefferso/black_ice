# Independent Cloud Run watchdog — read-only shadow candidate (#59)

**Development only.** This PR does not provision cloud resources, create credentials, change production workflows, or dispatch any forecast/watchdog runs.

## Future architecture, not yet deployed
Cloud Scheduler UTC `*/15 * * * *` → authenticated private Cloud Run `POST /check` → existing Python `read_publication` and `recovery_reason` → read-only GitHub Actions status → structured would-dispatch observation ONLY.

Shared production publication validation is imported; no independent policy fork. Shadow intentionally treats invalid/unavailable publication as unknown and fail-closed, **unlike the current production watchdog**, which may consider dispatch. This discrepancy must be reconciled before any real recovery authorization.

Use Cloud Scheduler OIDC identity scoped to `roles/run.invoker`, a separate runtime identity and **no Actions-write GitHub token**. Optional `GITHUB_READONLY_TOKEN` is Actions read only; public repository API without token may suffice under rate limits. The service is disabled without `BLACKICE_SHADOW_ONLY=1`. Cloud Run must be private with no unauthenticated invocations; use min instances 0, max instances 1, concurrency 1, request timeout 60s, bounded resources and separate billing alerts. These runtime limits are NOT durable duplicate protection. IAM, not request headers, is the security boundary. No resources or credentials authorized by this draft.

The supplied `cloud-shadow/Dockerfile` is a candidate build recipe only. There is no provisioning automation or scheduled/cloud invocation in this PR.

## Failure and observation policy
- Invalid/missing forecast, invalid/future timestamp, malformed GitHub response, unrecognized statuses, insufficient run history and incomplete >100 results in 36h all result in unknown/no would-dispatch.
- A successfully executed check returns HTTP 200 even when dependencies are unknown to avoid Scheduler retry amplification. Read structured decision and reason fields; HTTP 200 alone is not validated forecast availability.
- Log request arrival UTC, forecast age, GitHub workflow status/in-flight count, source generation, check duration, and `X-CloudScheduler-ScheduleTime` if supplied. Never infer a missing scheduled-time header or emit secrets/raw forecasts.
- Scheduler is at-least-once. Repeated would-dispatch candidates while the forecast remains stale are possible and are NOT actual dispatches. Track repeated candidate fingerprints in the observational analysis. Real dispatch requires separately reviewed durable lease/idempotency (for example Firestore transaction), expiration, authoritative post-lease recheck and 45-minute cooldown. Only then consider narrowly scoped dispatch of the existing GitHub watchdog, not the forecast.

## Offline testing
`tests/test_cloud_shadow.py` covers fresh/stale decisions, in-flight and cooldown suppression, invalid inputs, missing/truncated API history and disabled HTTP handler. The PR-only CI executes synthetic tests and syntax checks; no live publication fetch is part of these tests.

## Trial acceptance (NOT STARTED)
Seven consecutive 24-hour UTC days with **672 expected 15-minute slots**. A timely start is within **5 minutes** of expected slot; require at least **666/672 (≥99%)** timely starts, no gaps >30 min, zero false eligibility classifications, no unaccounted duplicate candidate fingerprints against independent replay, complete logs, failures and actual cost recorded. Repeated candidates may occur without a durable lock and are a blocker to automatic recovery rather than something to conceal. Count successes, delayed starts, unknown decisions, retries and duplicate deliveries separately; 672 successful HTTP responses alone are insufficient.

Owner gates: Dom independent code review → separate owner approval for cloud accounts/billing/credentials/private shadow deployment → seven-day measured trial → owner-approved durable duplicate and real dispatch implementation → separate **hourly publication** acceptance gate. A two-hour stale recovery threshold cannot prove sustained hourly delivery.

Preserve #14/#34 open, #20/#21 open, #22 blocked, #28–30 untouched. No physics, coefficients, forecast locations or published schema changes.
