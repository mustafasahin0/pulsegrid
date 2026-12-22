
# DowntimeImpactReport

GET /cost-profiles/impact — estimated downtime cost for a window.  Minutes come from incident lifespans (``started_at`` → ``resolved_at``, or → now while still open); USD figures come from the matching cost profile (service-specific first, org-wide as fallback). Incidents without any matching profile still count toward ``incident_count`` / ``total_downtime_minutes`` but add $0.

## Properties

Name | Type
------------ | -------------
`by_severity` | [Array&lt;ImpactSeverityBreakdown&gt;](ImpactSeverityBreakdown.md)
`days` | number
`incident_count` | number
`total_cost_usd` | number
`total_downtime_minutes` | number
`total_impact_usd` | number
`total_sla_penalty_usd` | number
`window_start` | Date

## Example

```typescript
import type { DowntimeImpactReport } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "by_severity": null,
  "days": null,
  "incident_count": null,
  "total_cost_usd": null,
  "total_downtime_minutes": null,
  "total_impact_usd": null,
  "total_sla_penalty_usd": null,
  "window_start": null,
} satisfies DowntimeImpactReport

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as DowntimeImpactReport
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


