
# StatusCheck


## Properties

Name | Type
------------ | -------------
`checked_at` | Date
`latency_ms` | number
`monitor_id` | number
`monitor_name` | string
`status` | string
`status_code` | number

## Example

```typescript
import type { StatusCheck } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "checked_at": null,
  "latency_ms": null,
  "monitor_id": null,
  "monitor_name": null,
  "status": null,
  "status_code": null,
} satisfies StatusCheck

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as StatusCheck
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


