
# InboundEventRead


## Properties

Name | Type
------------ | -------------
`external_id` | string
`id` | number
`incident_id` | number
`integration_id` | number
`org_id` | number
`payload_json` | string
`received_at` | Date
`severity` | string
`title` | string

## Example

```typescript
import type { InboundEventRead } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "external_id": null,
  "id": null,
  "incident_id": null,
  "integration_id": null,
  "org_id": null,
  "payload_json": null,
  "received_at": null,
  "severity": null,
  "title": null,
} satisfies InboundEventRead

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as InboundEventRead
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


