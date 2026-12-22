
# HeartbeatRead


## Properties

Name | Type
------------ | -------------
`created_at` | Date
`expected_interval_seconds` | number
`grace_seconds` | number
`id` | number
`is_active` | boolean
`last_payload` | string
`last_ping_at` | Date
`last_ping_ip` | string
`name` | string
`org_id` | number
`status` | string
`token` | string

## Example

```typescript
import type { HeartbeatRead } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "created_at": null,
  "expected_interval_seconds": null,
  "grace_seconds": null,
  "id": null,
  "is_active": null,
  "last_payload": null,
  "last_ping_at": null,
  "last_ping_ip": null,
  "name": null,
  "org_id": null,
  "status": null,
  "token": null,
} satisfies HeartbeatRead

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as HeartbeatRead
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


