
# AlertSilenceCreateRequest


## Properties

Name | Type
------------ | -------------
`ends_at` | Date
`match_severity` | string
`monitor_id` | number
`name` | string
`reason` | string
`starts_at` | Date

## Example

```typescript
import type { AlertSilenceCreateRequest } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "ends_at": null,
  "match_severity": null,
  "monitor_id": null,
  "name": null,
  "reason": null,
  "starts_at": null,
} satisfies AlertSilenceCreateRequest

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as AlertSilenceCreateRequest
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


