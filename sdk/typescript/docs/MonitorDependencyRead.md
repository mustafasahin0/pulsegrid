
# MonitorDependencyRead

One dependency edge with both endpoints resolved.  ``depends_on_monitor_status`` is the *depended-on* monitor\'s current ``last_status`` (\"up\" | \"down\" | \"degraded\" | None) — the same signal the worker consults for cascade suppression. Built manually by the router (names come from a batched monitor lookup, not the edge row).

## Properties

Name | Type
------------ | -------------
`created_at` | Date
`depends_on_monitor_id` | number
`depends_on_monitor_name` | string
`depends_on_monitor_status` | string
`id` | number
`monitor_id` | number
`monitor_name` | string

## Example

```typescript
import type { MonitorDependencyRead } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "created_at": null,
  "depends_on_monitor_id": null,
  "depends_on_monitor_name": null,
  "depends_on_monitor_status": null,
  "id": null,
  "monitor_id": null,
  "monitor_name": null,
} satisfies MonitorDependencyRead

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as MonitorDependencyRead
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


