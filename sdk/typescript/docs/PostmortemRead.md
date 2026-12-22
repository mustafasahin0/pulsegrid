
# PostmortemRead


## Properties

Name | Type
------------ | -------------
`action_items` | [Array&lt;ActionItem&gt;](ActionItem.md)
`created_at` | Date
`id` | number
`impact` | string
`incident_id` | number
`is_public` | boolean
`org_id` | number
`published_at` | Date
`root_cause` | string
`summary` | string
`updated_at` | Date

## Example

```typescript
import type { PostmortemRead } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "action_items": null,
  "created_at": null,
  "id": null,
  "impact": null,
  "incident_id": null,
  "is_public": null,
  "org_id": null,
  "published_at": null,
  "root_cause": null,
  "summary": null,
  "updated_at": null,
} satisfies PostmortemRead

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as PostmortemRead
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


