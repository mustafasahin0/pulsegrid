
# MaintenanceNoticeRead

One planned maintenance notice (:func:`GET /maintenance-windows/notices`).

## Properties

Name | Type
------------ | -------------
`created_at` | Date
`error_message` | string
`id` | number
`kind` | string
`org_id` | number
`scheduled_for` | Date
`sent_at` | Date
`status` | string
`window_id` | number

## Example

```typescript
import type { MaintenanceNoticeRead } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "created_at": null,
  "error_message": null,
  "id": null,
  "kind": null,
  "org_id": null,
  "scheduled_for": null,
  "sent_at": null,
  "status": null,
  "window_id": null,
} satisfies MaintenanceNoticeRead

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as MaintenanceNoticeRead
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


