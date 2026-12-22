
# ChaosDrillRead


## Properties

Name | Type
------------ | -------------
`created_at` | Date
`created_by_id` | number
`drill_type` | string
`ended_at` | Date
`hypothesis` | string
`id` | number
`name` | string
`org_id` | number
`outcome_notes` | string
`passed` | boolean
`service_id` | number
`started_at` | Date
`status` | string

## Example

```typescript
import type { ChaosDrillRead } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "created_at": null,
  "created_by_id": null,
  "drill_type": null,
  "ended_at": null,
  "hypothesis": null,
  "id": null,
  "name": null,
  "org_id": null,
  "outcome_notes": null,
  "passed": null,
  "service_id": null,
  "started_at": null,
  "status": null,
} satisfies ChaosDrillRead

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as ChaosDrillRead
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


