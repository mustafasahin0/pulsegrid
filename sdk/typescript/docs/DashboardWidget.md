
# DashboardWidget

One widget spec stored in ``custom_dashboards.widgets_json``.  ``monitor_id`` / ``group_id`` narrow a widget to a single monitor or group (validated against the org at write time); NULL means the widget covers the whole org. ``title`` overrides the type\'s default heading.

## Properties

Name | Type
------------ | -------------
`group_id` | number
`monitor_id` | number
`title` | string
`type` | string

## Example

```typescript
import type { DashboardWidget } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "group_id": null,
  "monitor_id": null,
  "title": null,
  "type": null,
} satisfies DashboardWidget

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as DashboardWidget
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


