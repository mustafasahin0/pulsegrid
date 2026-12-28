
# BriefingRead


## Properties

Name | Type
------------ | -------------
`cadence` | string
`created_at` | Date
`created_by` | number
`id` | number
`is_active` | boolean
`last_generated_at` | Date
`name` | string
`org_id` | number
`prompt` | string
`recipients` | Array&lt;string&gt;
`report_type` | string
`updated_at` | Date

## Example

```typescript
import type { BriefingRead } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "cadence": null,
  "created_at": null,
  "created_by": null,
  "id": null,
  "is_active": null,
  "last_generated_at": null,
  "name": null,
  "org_id": null,
  "prompt": null,
  "recipients": null,
  "report_type": null,
  "updated_at": null,
} satisfies BriefingRead

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as BriefingRead
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


