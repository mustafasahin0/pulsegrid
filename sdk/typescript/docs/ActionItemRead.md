
# ActionItemRead

One structured action item.  ``owner_name`` is resolved server-side (full name, falling back to email) so list views render without a second fetch; null when the item is unassigned or the user row is gone.

## Properties

Name | Type
------------ | -------------
`completed_at` | Date
`created_at` | Date
`description` | string
`due_date` | Date
`id` | number
`incident_id` | number
`org_id` | number
`owner_name` | string
`owner_user_id` | number
`postmortem_id` | number
`priority` | string
`status` | string
`title` | string

## Example

```typescript
import type { ActionItemRead } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "completed_at": null,
  "created_at": null,
  "description": null,
  "due_date": null,
  "id": null,
  "incident_id": null,
  "org_id": null,
  "owner_name": null,
  "owner_user_id": null,
  "postmortem_id": null,
  "priority": null,
  "status": null,
  "title": null,
} satisfies ActionItemRead

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as ActionItemRead
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


