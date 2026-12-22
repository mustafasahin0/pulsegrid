
# IncidentClusterRead

One recurring-incident pattern (a fingerprint group).

## Properties

Name | Type
------------ | -------------
`fingerprint` | string
`first_seen` | Date
`id` | number
`last_seen` | Date
`occurrence_count` | number
`org_id` | number
`title` | string

## Example

```typescript
import type { IncidentClusterRead } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "fingerprint": null,
  "first_seen": null,
  "id": null,
  "last_seen": null,
  "occurrence_count": null,
  "org_id": null,
  "title": null,
} satisfies IncidentClusterRead

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as IncidentClusterRead
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


