
# ConfigSnapshotListResponse

Paginated snapshot history — mirrors ``AuditLogListResponse``.

## Properties

Name | Type
------------ | -------------
`items` | [Array&lt;ConfigSnapshotRead&gt;](ConfigSnapshotRead.md)
`limit` | number
`offset` | number
`total` | number

## Example

```typescript
import type { ConfigSnapshotListResponse } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "items": null,
  "limit": null,
  "offset": null,
  "total": null,
} satisfies ConfigSnapshotListResponse

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as ConfigSnapshotListResponse
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


