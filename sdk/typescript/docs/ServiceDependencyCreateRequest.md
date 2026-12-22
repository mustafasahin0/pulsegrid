
# ServiceDependencyCreateRequest


## Properties

Name | Type
------------ | -------------
`depends_on_service_id` | number
`relationship_type` | string

## Example

```typescript
import type { ServiceDependencyCreateRequest } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "depends_on_service_id": null,
  "relationship_type": null,
} satisfies ServiceDependencyCreateRequest

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as ServiceDependencyCreateRequest
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


