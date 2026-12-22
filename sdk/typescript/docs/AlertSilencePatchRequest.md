
# AlertSilencePatchRequest

Partial update — omitted fields are untouched; explicit nulls clear the optional scope filters (``monitor_id`` / ``match_severity`` / ``reason``).  ``name`` and ``is_active`` are NOT NULL columns and cannot be nulled: the validator below rejects them with 422 (issue #135 — before that they reached commit and raised an unhandled IntegrityError, so this docstring was promising an enforcement the code did not have).  A null window bound is a *third* case and is deliberately not rejected here: ``update_silence`` skips explicit nulls on ``starts_at`` / ``ends_at`` (\"a no-op, not a wipe\"), so the stored bound survives and the endpoint answers 200. ``test_v6_silences`` pins that convention.

## Properties

Name | Type
------------ | -------------
`ends_at` | Date
`is_active` | boolean
`match_severity` | string
`monitor_id` | number
`name` | string
`reason` | string
`starts_at` | Date

## Example

```typescript
import type { AlertSilencePatchRequest } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "ends_at": null,
  "is_active": null,
  "match_severity": null,
  "monitor_id": null,
  "name": null,
  "reason": null,
  "starts_at": null,
} satisfies AlertSilencePatchRequest

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as AlertSilencePatchRequest
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


