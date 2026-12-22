
# PostmortemUpsertRequest


## Properties

Name | Type
------------ | -------------
`action_items` | [Array&lt;ActionItem&gt;](ActionItem.md)
`impact` | string
`is_public` | boolean
`root_cause` | string
`summary` | string

## Example

```typescript
import type { PostmortemUpsertRequest } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "action_items": null,
  "impact": null,
  "is_public": null,
  "root_cause": null,
  "summary": null,
} satisfies PostmortemUpsertRequest

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as PostmortemUpsertRequest
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


