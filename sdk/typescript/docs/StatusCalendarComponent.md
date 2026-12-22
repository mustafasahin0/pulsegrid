
# StatusCalendarComponent

One public component (monitor) with its daily uptime calendar.

## Properties

Name | Type
------------ | -------------
`days` | [Array&lt;StatusCalendarDay&gt;](StatusCalendarDay.md)
`is_active` | boolean
`monitor_id` | number
`name` | string
`uptime_percent` | number

## Example

```typescript
import type { StatusCalendarComponent } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "days": null,
  "is_active": null,
  "monitor_id": null,
  "name": null,
  "uptime_percent": null,
} satisfies StatusCalendarComponent

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as StatusCalendarComponent
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


