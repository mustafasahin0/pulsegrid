
# StatusCalendarDay


## Properties

Name | Type
------------ | -------------
`checks` | number
`date` | string
`downs` | number
`status` | string
`uptime_percent` | number

## Example

```typescript
import type { StatusCalendarDay } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "checks": null,
  "date": null,
  "downs": null,
  "status": null,
  "uptime_percent": null,
} satisfies StatusCalendarDay

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as StatusCalendarDay
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


