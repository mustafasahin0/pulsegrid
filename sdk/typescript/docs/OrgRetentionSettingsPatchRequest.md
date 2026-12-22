
# OrgRetentionSettingsPatchRequest

Partial update of the org\'s retention windows.  Every field is optional; an omitted field is left untouched. An *explicit* ``null`` resets the field to inherit the global default (the columns are nullable by design — the deliberate contrast with ``OrgQuotaPatchRequest``, whose NOT NULL columns reject nulls). Bounds mirror ``app.core.retention.WINDOWS`` and the ``RETENTION_*_DAYS`` config validation. ``extra=\"forbid\"`` rejects unknown fields with 422.

## Properties

Name | Type
------------ | -------------
`agent_investigations_days` | number
`anomaly_events_days` | number
`audit_logs_days` | number
`check_results_days` | number
`external_dependency_events_days` | number
`inbound_events_days` | number
`monitor_revisions_days` | number
`notification_deliveries_days` | number
`remediation_runs_days` | number
`report_runs_days` | number
`subscriber_notifications_days` | number
`synthetic_runs_days` | number
`webhook_deliveries_days` | number

## Example

```typescript
import type { OrgRetentionSettingsPatchRequest } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "agent_investigations_days": null,
  "anomaly_events_days": null,
  "audit_logs_days": null,
  "check_results_days": null,
  "external_dependency_events_days": null,
  "inbound_events_days": null,
  "monitor_revisions_days": null,
  "notification_deliveries_days": null,
  "remediation_runs_days": null,
  "report_runs_days": null,
  "subscriber_notifications_days": null,
  "synthetic_runs_days": null,
  "webhook_deliveries_days": null,
} satisfies OrgRetentionSettingsPatchRequest

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as OrgRetentionSettingsPatchRequest
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


