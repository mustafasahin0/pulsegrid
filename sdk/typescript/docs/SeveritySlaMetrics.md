
# SeveritySlaMetrics

SLA compliance for one severity bucket.  Rates are percentages over the incidents that have the relevant timestamp (acked / resolved); unacked or unresolved incidents count toward neither side and the rate stays None when there are no samples. Targets come from the org\'s policy row or the defaults.

## Properties

Name | Type
------------ | -------------
`ack_compliance_rate` | number
`ack_compliant` | number
`ack_target_minutes` | number
`ack_violations` | number
`resolve_compliance_rate` | number
`resolve_compliant` | number
`resolve_target_minutes` | number
`resolve_violations` | number
`severity` | string
`total_incidents` | number

## Example

```typescript
import type { SeveritySlaMetrics } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "ack_compliance_rate": null,
  "ack_compliant": null,
  "ack_target_minutes": null,
  "ack_violations": null,
  "resolve_compliance_rate": null,
  "resolve_compliant": null,
  "resolve_target_minutes": null,
  "resolve_violations": null,
  "severity": null,
  "total_incidents": null,
} satisfies SeveritySlaMetrics

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as SeveritySlaMetrics
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


