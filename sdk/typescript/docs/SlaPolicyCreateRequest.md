
# SlaPolicyCreateRequest


## Properties

Name | Type
------------ | -------------
`ack_target_minutes` | number
`resolve_target_minutes` | number
`severity` | string

## Example

```typescript
import type { SlaPolicyCreateRequest } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "ack_target_minutes": null,
  "resolve_target_minutes": null,
  "severity": null,
} satisfies SlaPolicyCreateRequest

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as SlaPolicyCreateRequest
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


