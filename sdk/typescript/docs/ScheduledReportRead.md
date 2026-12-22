
# ScheduledReportRead


## Properties

Name | Type
------------ | -------------
`cadence` | string
`created_at` | Date
`id` | number
`is_active` | boolean
`last_sent_at` | Date
`name` | string
`org_id` | number
`recipients` | Array&lt;string&gt;
`report_type` | string

## Example

```typescript
import type { ScheduledReportRead } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "cadence": null,
  "created_at": null,
  "id": null,
  "is_active": null,
  "last_sent_at": null,
  "name": null,
  "org_id": null,
  "recipients": null,
  "report_type": null,
} satisfies ScheduledReportRead

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as ScheduledReportRead
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


