
# IncidentRoleRead

One role assignment, with the assignee\'s display fields joined in (built manually in the router — not pure ORM mode).

## Properties

Name | Type
------------ | -------------
`assigned_at` | Date
`id` | number
`incident_id` | number
`role` | string
`user_email` | string
`user_id` | number
`user_name` | string

## Example

```typescript
import type { IncidentRoleRead } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "assigned_at": null,
  "id": null,
  "incident_id": null,
  "role": null,
  "user_email": null,
  "user_id": null,
  "user_name": null,
} satisfies IncidentRoleRead

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as IncidentRoleRead
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


