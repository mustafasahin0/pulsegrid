
# MaintenanceWindowRead


## Properties

Name | Type
------------ | -------------
`created_at` | Date
`created_by` | number
`ends_at` | Date
`id` | number
`is_public` | boolean
`monitor_id` | number
`next_occurrence_at` | Date
`notify_subscribers` | boolean
`org_id` | number
`parent_id` | number
`recurrence` | string
`recurrence_days` | string
`recurrence_interval` | number
`recurrence_until` | Date
`starts_at` | Date
`title` | string

## Example

```typescript
import type { MaintenanceWindowRead } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "created_at": null,
  "created_by": null,
  "ends_at": null,
  "id": null,
  "is_public": null,
  "monitor_id": null,
  "next_occurrence_at": null,
  "notify_subscribers": null,
  "org_id": null,
  "parent_id": null,
  "recurrence": null,
  "recurrence_days": null,
  "recurrence_interval": null,
  "recurrence_until": null,
  "starts_at": null,
  "title": null,
} satisfies MaintenanceWindowRead

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as MaintenanceWindowRead
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


