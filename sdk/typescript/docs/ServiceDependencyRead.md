
# ServiceDependencyRead

One dependency edge, with both endpoint service names for display.

## Properties

Name | Type
------------ | -------------
`depends_on_name` | string
`depends_on_service_id` | number
`id` | number
`relationship_type` | string
`service_id` | number
`service_name` | string

## Example

```typescript
import type { ServiceDependencyRead } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "depends_on_name": null,
  "depends_on_service_id": null,
  "id": null,
  "relationship_type": null,
  "service_id": null,
  "service_name": null,
} satisfies ServiceDependencyRead

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as ServiceDependencyRead
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


