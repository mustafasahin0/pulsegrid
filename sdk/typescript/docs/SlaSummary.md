
# SlaSummary


## Properties

Name | Type
------------ | -------------
`avg_uptime_percent` | number
`monitor_count` | number
`total_checks` | number
`total_downtime_minutes` | number
`total_incidents` | number

## Example

```typescript
import type { SlaSummary } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "avg_uptime_percent": null,
  "monitor_count": null,
  "total_checks": null,
  "total_downtime_minutes": null,
  "total_incidents": null,
} satisfies SlaSummary

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as SlaSummary
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


