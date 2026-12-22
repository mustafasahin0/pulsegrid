
# IncidentCreateRequest


## Properties

Name | Type
------------ | -------------
`monitor_id` | number
`severity` | string
`title` | string

## Example

```typescript
import type { IncidentCreateRequest } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "monitor_id": null,
  "severity": null,
  "title": null,
} satisfies IncidentCreateRequest

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as IncidentCreateRequest
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


