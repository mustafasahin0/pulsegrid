
# SlaMonitorRow


## Properties

Name | Type
------------ | -------------
`downtime_minutes` | number
`incident_count` | number
`monitor_id` | number
`name` | string
`total_checks` | number
`uptime_percent` | number

## Example

```typescript
import type { SlaMonitorRow } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "downtime_minutes": null,
  "incident_count": null,
  "monitor_id": null,
  "name": null,
  "total_checks": null,
  "uptime_percent": null,
} satisfies SlaMonitorRow

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as SlaMonitorRow
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


