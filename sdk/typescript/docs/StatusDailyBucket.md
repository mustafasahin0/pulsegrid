
# StatusDailyBucket

One day of check history for a monitor (V3.3 90-day bar strip).  ``status`` is the worst-of-day aggregate (down > degraded > up); ``\"none\"`` means no checks were recorded that day.

## Properties

Name | Type
------------ | -------------
`checks` | number
`date` | string
`downs` | number
`status` | string

## Example

```typescript
import type { StatusDailyBucket } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "checks": null,
  "date": null,
  "downs": null,
  "status": null,
} satisfies StatusDailyBucket

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as StatusDailyBucket
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


