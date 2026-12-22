
# ReportRunRead

One generated run — built manually in the router (``summary`` is the parsed ``summary_json`` payload, not an ORM column).

## Properties

Name | Type
------------ | -------------
`created_at` | Date
`id` | number
`period_end` | Date
`period_start` | Date
`report_id` | number
`status` | string
`summary` | { [key: string]: any; }

## Example

```typescript
import type { ReportRunRead } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "created_at": null,
  "id": null,
  "period_end": null,
  "period_start": null,
  "report_id": null,
  "status": null,
  "summary": null,
} satisfies ReportRunRead

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as ReportRunRead
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


