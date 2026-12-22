
# MonitorRevisionRead

One recorded point in a monitor\'s configuration history.

## Properties

Name | Type
------------ | -------------
`change_summary` | string
`changed_by_id` | number
`created_at` | Date
`id` | number
`monitor_id` | number
`snapshot` | { [key: string]: any; }
`version` | number

## Example

```typescript
import type { MonitorRevisionRead } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "change_summary": null,
  "changed_by_id": null,
  "created_at": null,
  "id": null,
  "monitor_id": null,
  "snapshot": null,
  "version": null,
} satisfies MonitorRevisionRead

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as MonitorRevisionRead
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


