
# ExternalDependencyCreateRequest


## Properties

Name | Type
------------ | -------------
`name` | string
`provider` | string
`status_url` | string

## Example

```typescript
import type { ExternalDependencyCreateRequest } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "name": null,
  "provider": null,
  "status_url": null,
} satisfies ExternalDependencyCreateRequest

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as ExternalDependencyCreateRequest
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


