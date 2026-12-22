
# AlertSilenceRead


## Properties

Name | Type
------------ | -------------
`created_at` | Date
`created_by_id` | number
`ends_at` | Date
`id` | number
`is_active` | boolean
`match_severity` | string
`monitor_id` | number
`name` | string
`org_id` | number
`reason` | string
`starts_at` | Date
`suppressed_count` | number

## Example

```typescript
import type { AlertSilenceRead } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "created_at": null,
  "created_by_id": null,
  "ends_at": null,
  "id": null,
  "is_active": null,
  "match_severity": null,
  "monitor_id": null,
  "name": null,
  "org_id": null,
  "reason": null,
  "starts_at": null,
  "suppressed_count": null,
} satisfies AlertSilenceRead

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as AlertSilenceRead
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


