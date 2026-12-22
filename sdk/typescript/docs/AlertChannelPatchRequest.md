
# AlertChannelPatchRequest


## Properties

Name | Type
------------ | -------------
`active_hours` | Array&lt;{ [key: string]: any; }&gt;
`config` | { [key: string]: any; }
`is_active` | boolean

## Example

```typescript
import type { AlertChannelPatchRequest } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "active_hours": null,
  "config": null,
  "is_active": null,
} satisfies AlertChannelPatchRequest

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as AlertChannelPatchRequest
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


