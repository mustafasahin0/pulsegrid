
# HeartbeatUpdateRequest

Partial update — omitted fields are untouched.  Every patchable column is NOT NULL on ``Heartbeat`` (the status / last-ping columns are owned by the ping ingest and the check worker), so an explicit ``null`` is rejected with a 422 rather than being written into the row and failing at commit (#133).

## Properties

Name | Type
------------ | -------------
`expected_interval_seconds` | number
`grace_seconds` | number
`is_active` | boolean
`name` | string

## Example

```typescript
import type { HeartbeatUpdateRequest } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "expected_interval_seconds": null,
  "grace_seconds": null,
  "is_active": null,
  "name": null,
} satisfies HeartbeatUpdateRequest

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as HeartbeatUpdateRequest
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


