
# IncidentTemplateDeclareRequest

Per-call overrides for a quick-declare; anything omitted falls back to the template\'s defaults.

## Properties

Name | Type
------------ | -------------
`is_public` | boolean
`message` | string
`monitor_id` | number
`severity` | string
`title` | string

## Example

```typescript
import type { IncidentTemplateDeclareRequest } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "is_public": null,
  "message": null,
  "monitor_id": null,
  "severity": null,
  "title": null,
} satisfies IncidentTemplateDeclareRequest

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as IncidentTemplateDeclareRequest
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


