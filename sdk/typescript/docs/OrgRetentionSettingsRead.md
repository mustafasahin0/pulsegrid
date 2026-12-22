
# OrgRetentionSettingsRead

Stored retention windows plus resolved effective values.  Stored ``*_days`` are NULL when inheriting; ``effective_*_days`` is the stored value or the global default, computed by the handler via ``app.core.retention.resolve_effective_days`` (never ORM-mapped).

## Properties

Name | Type
------------ | -------------
`agent_investigations_days` | number
`anomaly_events_days` | number
`audit_logs_days` | number
`check_results_days` | number
`effective_agent_investigations_days` | number
`effective_anomaly_events_days` | number
`effective_audit_logs_days` | number
`effective_check_results_days` | number
`effective_external_dependency_events_days` | number
`effective_inbound_events_days` | number
`effective_monitor_revisions_days` | number
`effective_notification_deliveries_days` | number
`effective_remediation_runs_days` | number
`effective_report_runs_days` | number
`effective_subscriber_notifications_days` | number
`effective_synthetic_runs_days` | number
`effective_webhook_deliveries_days` | number
`external_dependency_events_days` | number
`id` | number
`inbound_events_days` | number
`last_purged_at` | Date
`monitor_revisions_days` | number
`notification_deliveries_days` | number
`org_id` | number
`remediation_runs_days` | number
`report_runs_days` | number
`subscriber_notifications_days` | number
`synthetic_runs_days` | number
`updated_at` | Date
`webhook_deliveries_days` | number

## Example

```typescript
import type { OrgRetentionSettingsRead } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "agent_investigations_days": null,
  "anomaly_events_days": null,
  "audit_logs_days": null,
  "check_results_days": null,
  "effective_agent_investigations_days": null,
  "effective_anomaly_events_days": null,
  "effective_audit_logs_days": null,
  "effective_check_results_days": null,
  "effective_external_dependency_events_days": null,
  "effective_inbound_events_days": null,
  "effective_monitor_revisions_days": null,
  "effective_notification_deliveries_days": null,
  "effective_remediation_runs_days": null,
  "effective_report_runs_days": null,
  "effective_subscriber_notifications_days": null,
  "effective_synthetic_runs_days": null,
  "effective_webhook_deliveries_days": null,
  "external_dependency_events_days": null,
  "id": null,
  "inbound_events_days": null,
  "last_purged_at": null,
  "monitor_revisions_days": null,
  "notification_deliveries_days": null,
  "org_id": null,
  "remediation_runs_days": null,
  "report_runs_days": null,
  "subscriber_notifications_days": null,
  "synthetic_runs_days": null,
  "updated_at": null,
  "webhook_deliveries_days": null,
} satisfies OrgRetentionSettingsRead

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as OrgRetentionSettingsRead
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


