
# InboundIntegrationRead


## Properties

Name | Type
------------ | -------------
`auto_create_incident` | boolean
`created_at` | Date
`default_severity` | string
`events_received` | number
`id` | number
`ingest_token` | string
`is_active` | boolean
`name` | string
`org_id` | number
`source_type` | string

## Example

```typescript
import type { InboundIntegrationRead } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "auto_create_incident": null,
  "created_at": null,
  "default_severity": null,
  "events_received": null,
  "id": null,
  "ingest_token": null,
  "is_active": null,
  "name": null,
  "org_id": null,
  "source_type": null,
} satisfies InboundIntegrationRead

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as InboundIntegrationRead
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


