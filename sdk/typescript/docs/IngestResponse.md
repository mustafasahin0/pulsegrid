
# IngestResponse

Receipt for one public ingest call.

## Properties

Name | Type
------------ | -------------
`event_id` | number
`incident_id` | number
`received` | boolean

## Example

```typescript
import type { IngestResponse } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "event_id": null,
  "incident_id": null,
  "received": null,
} satisfies IngestResponse

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as IngestResponse
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


