
# ConfigSnapshotRead


## Properties

Name | Type
------------ | -------------
`created_at` | Date
`created_by_id` | number
`format` | string
`id` | number
`monitors_count` | number
`name` | string
`org_id` | number
`payload_json` | string
`slos_count` | number

## Example

```typescript
import type { ConfigSnapshotRead } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "created_at": null,
  "created_by_id": null,
  "format": null,
  "id": null,
  "monitors_count": null,
  "name": null,
  "org_id": null,
  "payload_json": null,
  "slos_count": null,
} satisfies ConfigSnapshotRead

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as ConfigSnapshotRead
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


