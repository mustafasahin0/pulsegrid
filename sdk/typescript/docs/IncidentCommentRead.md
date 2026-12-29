
# IncidentCommentRead


## Properties

Name | Type
------------ | -------------
`author_email` | string
`author_id` | number
`author_name` | string
`body` | string
`created_at` | Date
`edited_at` | Date
`id` | number
`incident_id` | number
`is_deleted` | boolean
`mentioned_user_ids` | Array&lt;number&gt;
`org_id` | number

## Example

```typescript
import type { IncidentCommentRead } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "author_email": null,
  "author_id": null,
  "author_name": null,
  "body": null,
  "created_at": null,
  "edited_at": null,
  "id": null,
  "incident_id": null,
  "is_deleted": null,
  "mentioned_user_ids": null,
  "org_id": null,
} satisfies IncidentCommentRead

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as IncidentCommentRead
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


