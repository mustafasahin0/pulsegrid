
# ScheduledReportPatchRequest

Partial update — every column is NOT NULL, so an explicit null on any field is a 422.

## Properties

Name | Type
------------ | -------------
`cadence` | string
`is_active` | boolean
`name` | string
`recipients` | Array&lt;string&gt;
`report_type` | string

## Example

```typescript
import type { ScheduledReportPatchRequest } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "cadence": null,
  "is_active": null,
  "name": null,
  "recipients": null,
  "report_type": null,
} satisfies ScheduledReportPatchRequest

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as ScheduledReportPatchRequest
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


