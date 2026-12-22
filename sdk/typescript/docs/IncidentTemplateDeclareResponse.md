
# IncidentTemplateDeclareResponse

Result of a quick-declare: the incident, plus the attached run run (when the template had a default runbook).

## Properties

Name | Type
------------ | -------------
`incident` | [IncidentRead](IncidentRead.md)
`runbook_run_id` | number

## Example

```typescript
import type { IncidentTemplateDeclareResponse } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "incident": null,
  "runbook_run_id": null,
} satisfies IncidentTemplateDeclareResponse

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as IncidentTemplateDeclareResponse
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


