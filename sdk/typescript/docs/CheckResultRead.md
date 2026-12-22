
# CheckResultRead


## Properties

Name | Type
------------ | -------------
`assertion_error` | string
`checked_at` | Date
`error_message` | string
`id` | number
`latency_ms` | number
`monitor_id` | number
`region` | string
`ssl_expiry_days` | number
`status` | string
`status_code` | number

## Example

```typescript
import type { CheckResultRead } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "assertion_error": null,
  "checked_at": null,
  "error_message": null,
  "id": null,
  "latency_ms": null,
  "monitor_id": null,
  "region": null,
  "ssl_expiry_days": null,
  "status": null,
  "status_code": null,
} satisfies CheckResultRead

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as CheckResultRead
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


