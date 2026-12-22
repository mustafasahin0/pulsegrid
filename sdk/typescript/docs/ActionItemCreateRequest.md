
# ActionItemCreateRequest

``POST /action-items`` body.  ``incident_id`` / ``postmortem_id`` must reference rows in the caller\'s org (404 otherwise) and ``owner_user_id`` must be an org member. A body arriving with ``status=\"done\"`` is stamped ``completed_at`` immediately — the column is never accepted from the client.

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
import type { ActionItemCreateRequest } from '@pulsegrid/sdk'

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
} satisfies ActionItemCreateRequest

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as ActionItemCreateRequest
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


