
# CopilotExecuteResponse


## Properties

Name | Type
------------ | -------------
`certificate` | [CertificateRead](CertificateRead.md)
`deleted_id` | number
`deleted_name` | string
`escalation_policy` | [EscalationPolicyRead](EscalationPolicyRead.md)
`fallback` | boolean
`fallback_reason` | string
`heartbeat` | [HeartbeatRead](HeartbeatRead.md)
`incident_comment` | [IncidentCommentRead](IncidentCommentRead.md)
`kind` | string
`maintenance_window` | [MaintenanceWindowRead](MaintenanceWindowRead.md)
`monitor` | [MonitorRead](MonitorRead.md)
`monitor_dependency` | [MonitorDependencyRead](MonitorDependencyRead.md)
`oncall_schedule` | [ScheduleRead](ScheduleRead.md)
`query` | string
`route` | string
`routing_rule` | [RoutingRuleRead](RoutingRuleRead.md)
`runbook` | [RunbookRead](RunbookRead.md)
`service` | [ServiceRead](ServiceRead.md)
`silence` | [SilenceRow](SilenceRow.md)
`sla_policy` | [SlaPolicyRow](SlaPolicyRow.md)
`slo` | [SloRead](SloRead.md)

## Example

```typescript
import type { CopilotExecuteResponse } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "certificate": null,
  "deleted_id": null,
  "deleted_name": null,
  "escalation_policy": null,
  "fallback": null,
  "fallback_reason": null,
  "heartbeat": null,
  "incident_comment": null,
  "kind": null,
  "maintenance_window": null,
  "monitor": null,
  "monitor_dependency": null,
  "oncall_schedule": null,
  "query": null,
  "route": null,
  "routing_rule": null,
  "runbook": null,
  "service": null,
  "silence": null,
  "sla_policy": null,
  "slo": null,
} satisfies CopilotExecuteResponse

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as CopilotExecuteResponse
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


