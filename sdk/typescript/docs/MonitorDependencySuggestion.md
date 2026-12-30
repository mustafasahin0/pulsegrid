
# MonitorDependencySuggestion


## Properties

Name | Type
------------ | -------------
`depends_on_monitor_id` | number
`depends_on_monitor_name` | string
`monitor_id` | number
`monitor_name` | string
`shared_value` | string
`signal` | string

## Example

```typescript
import type { MonitorDependencySuggestion } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "depends_on_monitor_id": null,
  "depends_on_monitor_name": null,
  "monitor_id": null,
  "monitor_name": null,
  "shared_value": null,
  "signal": null,
} satisfies MonitorDependencySuggestion

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as MonitorDependencySuggestion
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


