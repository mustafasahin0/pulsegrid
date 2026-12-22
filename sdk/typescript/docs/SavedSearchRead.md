
# SavedSearchRead


## Properties

Name | Type
------------ | -------------
`created_at` | Date
`entity_types` | Array&lt;string&gt;
`id` | number
`name` | string
`org_id` | number
`query` | string
`user_id` | number

## Example

```typescript
import type { SavedSearchRead } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "created_at": null,
  "entity_types": null,
  "id": null,
  "name": null,
  "org_id": null,
  "query": null,
  "user_id": null,
} satisfies SavedSearchRead

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as SavedSearchRead
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


