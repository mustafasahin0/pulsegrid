
# RevisionDiffResponse

Field-level diff between two revisions of one monitor.  ``changes`` lists only the fields whose values differ (in ``MONITOR_CONFIG_FIELDS`` order); an empty list means the two revisions describe the same configuration.

## Properties

Name | Type
------------ | -------------
`changes` | [Array&lt;RevisionDiffChange&gt;](RevisionDiffChange.md)
`from_revision_id` | number
`from_version` | number
`monitor_id` | number
`to_revision_id` | number
`to_version` | number

## Example

```typescript
import type { RevisionDiffResponse } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "changes": null,
  "from_revision_id": null,
  "from_version": null,
  "monitor_id": null,
  "to_revision_id": null,
  "to_version": null,
} satisfies RevisionDiffResponse

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as RevisionDiffResponse
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


