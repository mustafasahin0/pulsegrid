
# MonitorBulkRequest

One action over many monitors at once — every id must belong to the org (the router 404s otherwise; there is no partial application).  ``assign_group`` requires ``group_id`` (an explicit null ungroups); ``add_tag`` requires ``tags`` and merges them into each monitor\'s existing tags without duplicating.

## Properties

Name | Type
------------ | -------------
`action` | string
`group_id` | number
`monitor_ids` | Array&lt;number&gt;
`tags` | Array&lt;string&gt;

## Example

```typescript
import type { MonitorBulkRequest } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "action": null,
  "group_id": null,
  "monitor_ids": null,
  "tags": null,
} satisfies MonitorBulkRequest

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as MonitorBulkRequest
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


