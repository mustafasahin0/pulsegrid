
# InboundIntegrationPatchRequest

Partial update — only the provided fields change.  All columns are NOT NULL, so an explicit ``null`` for any of them is rejected (toggling means sending ``false``/``true``).

## Properties

Name | Type
------------ | -------------
`auto_create_incident` | boolean
`default_severity` | string
`is_active` | boolean
`name` | string
`source_type` | string

## Example

```typescript
import type { InboundIntegrationPatchRequest } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "auto_create_incident": null,
  "default_severity": null,
  "is_active": null,
  "name": null,
  "source_type": null,
} satisfies InboundIntegrationPatchRequest

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as InboundIntegrationPatchRequest
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


