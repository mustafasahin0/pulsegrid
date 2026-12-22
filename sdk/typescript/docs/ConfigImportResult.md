
# ConfigImportResult

POST /config/import response (preview or apply).  ``snapshot_id`` is set only on a real apply — dry runs write nothing, not even a snapshot row.

## Properties

Name | Type
------------ | -------------
`dry_run` | boolean
`items` | [Array&lt;ConfigImportItem&gt;](ConfigImportItem.md)
`monitors_created` | number
`monitors_updated` | number
`slos_created` | number
`slos_updated` | number
`snapshot_id` | number

## Example

```typescript
import type { ConfigImportResult } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "dry_run": null,
  "items": null,
  "monitors_created": null,
  "monitors_updated": null,
  "slos_created": null,
  "slos_updated": null,
  "snapshot_id": null,
} satisfies ConfigImportResult

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as ConfigImportResult
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


