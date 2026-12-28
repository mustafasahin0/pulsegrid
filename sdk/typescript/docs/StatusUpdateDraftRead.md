
# StatusUpdateDraftRead


## Properties

Name | Type
------------ | -------------
`created_at` | Date
`created_by` | number
`id` | number
`incident_id` | number
`is_public` | boolean
`message` | string
`org_id` | number
`source` | string
`status` | string
`updated_at` | Date

## Example

```typescript
import type { StatusUpdateDraftRead } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "created_at": null,
  "created_by": null,
  "id": null,
  "incident_id": null,
  "is_public": null,
  "message": null,
  "org_id": null,
  "source": null,
  "status": null,
  "updated_at": null,
} satisfies StatusUpdateDraftRead

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as StatusUpdateDraftRead
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


