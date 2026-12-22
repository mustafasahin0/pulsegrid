
# StatusUpcomingMaintenance

One upcoming public maintenance window (V13.2).  Used both in the status page payload (``upcoming_maintenance``) and by ``GET /public/status/{slug}/maintenance``.

## Properties

Name | Type
------------ | -------------
`ends_at` | Date
`id` | number
`is_recurring` | boolean
`monitor_name` | string
`starts_at` | Date
`title` | string

## Example

```typescript
import type { StatusUpcomingMaintenance } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "ends_at": null,
  "id": null,
  "is_recurring": null,
  "monitor_name": null,
  "starts_at": null,
  "title": null,
} satisfies StatusUpcomingMaintenance

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as StatusUpcomingMaintenance
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


