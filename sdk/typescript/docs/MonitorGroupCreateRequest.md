
# MonitorGroupCreateRequest


## Properties

Name | Type
------------ | -------------
`color` | string
`description` | string
`name` | string
`slug` | string

## Example

```typescript
import type { MonitorGroupCreateRequest } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "color": null,
  "description": null,
  "name": null,
  "slug": null,
} satisfies MonitorGroupCreateRequest

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as MonitorGroupCreateRequest
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


