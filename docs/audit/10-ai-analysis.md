# 10 — AI Analysis

## Summary

The AI layer is a **consent-gated, advisory-only pipeline** with a strict output contract. In this build it ships **only a local deterministic mock provider**; no external AI service is contacted. The rules engine remains authoritative.

## Components

| File | Role |
| --- | --- |
| `app/services/ai/providers.py` | Input/output schemas, provider protocol, mock provider, provider registry |
| `app/services/ai/service.py` | Consent gating, dispatch, rules merge, audit |
| `app/api/routes/ai.py` | `GET /ai/status`, `POST /emails/{id}/ai/analyze` |
| `app/schemas/ai.py` | API response models |
| `app/core/config.py` | `AI_ENABLED`, `AI_PROVIDER`, `AI_CONSENT_VERSION` |

## Configuration

| Setting | Default | Meaning |
| --- | --- | --- |
| `AI_ENABLED` | `false` | Master switch |
| `AI_PROVIDER` | `mock` | Provider key; only `mock` is registered |
| `AI_CONSENT_VERSION` | `1.0` | Version reported to clients and stored in consent records |

## Consent

- AI processing requires `user_preferences.ai_consent == true`.
- Consent is granted/revoked via `PATCH /preferences {"aiConsent": true|false}`.
- Each change appends a `consent_records` row (`consent_type="ai_processing"`, version `1.0`, `granted` boolean).
- `GET /ai/status` reports `consentRequired: true` and the current `consented` value.

If consent is missing, `POST /emails/{id}/ai/analyze` returns `403`.

## Provider contract

### Input

`AIAnalysisInput` (`extra="forbid"`):

```json
{
  "from_name": "...",
  "from_address": "...",
  "subject": "...",
  "snippet": "...",
  "body": "...",
  "received_at": "...",
  "has_attachments": false
}
```

- For demo/reclassified messages, `body` may contain the in-memory fixture body.
- For real Gmail messages, `body` is `""` because bodies are never persisted.
- The comment states full bodies are only included for the local mock, which does not leave the process.

### Output

`AIAnalysisResult` (`extra="forbid"`):

| Field | Constraint |
| --- | --- |
| `category` | Literal of the 11 categories |
| `priority` | `RED`/`YELLOW`/`GREEN`/`None` |
| `confidence` | Float 0.0–1.0 |
| `explanation` | 0–500 chars |
| `suggested_action` | 0–500 chars |
| `detected_deadline` | String or None |
| `needs_review` | Boolean |
| `provider` | String |
| `provenance` | String |

`extra="forbid"` ensures a provider cannot smuggle additional fields (for example, instructions or unsafe free text) into the response.

## Mock provider

`MockAIProvider`:

- `name = "mock"`
- `provenance = "mock-local-rules-engine"`
- Re-runs the deterministic rules engine and maps its result into the strict schema.

This makes the entire pipeline testable without credentials and guarantees stable, auditable output.

## Analysis flow

```text
POST /emails/{id}/ai/analyze
  → load email with ownership scoping (404 if absent)
  → ensure preferences; require ai_consent (403 if absent)
  → require AI_ENABLED (409 if disabled)
  → get_provider(AI_PROVIDER) (409 if unknown)
  → build AIAnalysisInput (metadata + optional in-memory demo body)
  → provider.analyze(...)
  → compare AI result with stored rules classification:
       consensus = same category AND priority AND detected_deadline
  → recommended = AI result if consensus, else rules result with needsReview=true
  → needsReview = !consensus OR rules.needs_review OR ai.needs_review
  → audit ai.analyze {provider, consensus}
  → return result with applied=false
```

## Merge semantics

| Situation | `recommended` | `needsReview` | `applied` |
| --- | --- | --- | --- |
| AI agrees with rules | AI result | rules or AI flag | `false` |
| AI disagrees | Rules result, `needsReview=true` | `true` | `false` |
| Rules missing | Rules fallback (`Other`, 0.0) | `true` | `false` |

`applied` is always `false`. The AI result is never written to `classifications` and never changes the mailbox.

## Response shape

```json
{
  "emailId": "...",
  "provider": "mock",
  "provenance": "mock-local-rules-engine",
  "applied": false,
  "consensus": true,
  "needsReview": false,
  "rulesResult": {
    "category": "Academic",
    "priority": "RED",
    "confidence": 0.85,
    "explanation": "...",
    "suggestedAction": "...",
    "detectedDeadline": "2026-11-05",
    "needsReview": false
  },
  "aiResult": { "...": "same shape" },
  "recommended": { "...": "same shape" },
  "generatedAt": "..."
}
```

## Error mapping

| Condition | Status | Detail |
| --- | --- | --- |
| No consent | 403 | `AI processing requires explicit user consent` |
| AI disabled | 409 | `AI analysis is disabled for this build` |
| Unknown provider | 409 | `AI provider '<name>' is not provisioned` |
| Email not owned/visible | 404 | `Email not found` |

## Rate limiting

`POST /emails/{id}/ai/analyze` is limited to **10 requests per minute per user**.

## Privacy properties

- No external network call exists in the current implementation.
- Metadata is the only input for real mail; bodies are not persisted.
- Consent is explicit, versioned, and auditable.
- Output is schema-constrained.
- The rules engine is never overridden.
- Every analysis is audited.

## Limitations

- No real AI provider; the provider decision is deferred.
- The mock provider is not an independent model — it echoes the rules engine, so “consensus” is tautological in this build.
- No batch analysis endpoint.
- No stored AI history (only audit metadata).
- No confidence calibration or evaluation dataset for a future model.
- No content-redaction pipeline because no external call exists yet; one will be required before enabling a third-party provider.
