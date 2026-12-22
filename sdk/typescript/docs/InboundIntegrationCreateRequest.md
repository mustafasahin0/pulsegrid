
# InboundIntegrationCreateRequest


## Properties

Name | Type
------------ | -------------
`auto_create_incident` | boolean
`default_severity` | string
`name` | string
`source_type` | string

## Example

```typescript
import type { InboundIntegrationCreateRequest } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "auto_create_incident": null,
  "default_severity": null,
  "name": null,
  "source_type": null,
} satisfies InboundIntegrationCreateRequest

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as InboundIntegrationCreateRequest
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


