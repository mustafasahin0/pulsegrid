
# StatusMonitor


## Properties

Name | Type
------------ | -------------
`daily_buckets` | [Array&lt;StatusDailyBucket&gt;](StatusDailyBucket.md)
`id` | number
`is_active` | boolean
`last_checked_at` | Date
`last_status` | string
`name` | string
`uptime_percent_24h` | number

## Example

```typescript
import type { StatusMonitor } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "daily_buckets": null,
  "id": null,
  "is_active": null,
  "last_checked_at": null,
  "last_status": null,
  "name": null,
  "uptime_percent_24h": null,
} satisfies StatusMonitor

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as StatusMonitor
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


