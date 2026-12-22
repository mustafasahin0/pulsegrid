
# IncidentRead


## Properties

Name | Type
------------ | -------------
`acknowledged_at` | Date
`acknowledged_by` | number
`created_at` | Date
`fingerprint` | string
`heartbeat_id` | number
`id` | number
`monitor_id` | number
`org_id` | number
`resolved_at` | Date
`severity` | string
`started_at` | Date
`status` | string
`suppressed_by_dependency` | boolean
`title` | string

## Example

```typescript
import type { IncidentRead } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "acknowledged_at": null,
  "acknowledged_by": null,
  "created_at": null,
  "fingerprint": null,
  "heartbeat_id": null,
  "id": null,
  "monitor_id": null,
  "org_id": null,
  "resolved_at": null,
  "severity": null,
  "started_at": null,
  "status": null,
  "suppressed_by_dependency": null,
  "title": null,
} satisfies IncidentRead

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as IncidentRead
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


