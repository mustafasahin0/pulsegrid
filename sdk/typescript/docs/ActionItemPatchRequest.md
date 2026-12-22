
# ActionItemPatchRequest

``PATCH /action-items/{id}`` body — only the fields present change.  Moving ``status`` to ``done`` stamps ``completed_at``; moving away from ``done`` clears it. Explicit nulls clear the optional links, owner and due date.

## Properties

Name | Type
------------ | -------------
`description` | string
`due_date` | Date
`incident_id` | number
`owner_user_id` | number
`postmortem_id` | number
`priority` | string
`status` | string
`title` | string

## Example

```typescript
import type { ActionItemPatchRequest } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "description": null,
  "due_date": null,
  "incident_id": null,
  "owner_user_id": null,
  "postmortem_id": null,
  "priority": null,
  "status": null,
  "title": null,
} satisfies ActionItemPatchRequest

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as ActionItemPatchRequest
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


