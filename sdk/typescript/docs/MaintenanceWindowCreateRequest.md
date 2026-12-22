
# MaintenanceWindowCreateRequest


## Properties

Name | Type
------------ | -------------
`ends_at` | Date
`is_public` | boolean
`monitor_id` | number
`notify_subscribers` | boolean
`recurrence` | string
`recurrence_days` | string
`recurrence_interval` | number
`recurrence_until` | Date
`starts_at` | Date
`title` | string

## Example

```typescript
import type { MaintenanceWindowCreateRequest } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "ends_at": null,
  "is_public": null,
  "monitor_id": null,
  "notify_subscribers": null,
  "recurrence": null,
  "recurrence_days": null,
  "recurrence_interval": null,
  "recurrence_until": null,
  "starts_at": null,
  "title": null,
} satisfies MaintenanceWindowCreateRequest

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as MaintenanceWindowCreateRequest
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


