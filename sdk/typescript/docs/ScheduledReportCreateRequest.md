
# ScheduledReportCreateRequest


## Properties

Name | Type
------------ | -------------
`cadence` | string
`name` | string
`recipients` | Array&lt;string&gt;
`report_type` | string

## Example

```typescript
import type { ScheduledReportCreateRequest } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "cadence": null,
  "name": null,
  "recipients": null,
  "report_type": null,
} satisfies ScheduledReportCreateRequest

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as ScheduledReportCreateRequest
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


