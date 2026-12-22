
# ApiKeyCreated

Creation response — carries the raw key exactly once.

## Properties

Name | Type
------------ | -------------
`created_at` | Date
`id` | number
`key` | string
`key_prefix` | string
`last_used_at` | Date
`name` | string
`org_id` | number
`scopes` | Array&lt;string&gt;

## Example

```typescript
import type { ApiKeyCreated } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "created_at": null,
  "id": null,
  "key": null,
  "key_prefix": null,
  "last_used_at": null,
  "name": null,
  "org_id": null,
  "scopes": null,
} satisfies ApiKeyCreated

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as ApiKeyCreated
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


