
# NoisiestMonitorStats

One monitor\'s incident-noise profile plus tuning suggestions.

## Properties

Name | Type
------------ | -------------
`fast_auto_resolved_count` | number
`flap_count` | number
`incident_count` | number
`monitor_id` | number
`name` | string
`suggestions` | Array&lt;string&gt;

## Example

```typescript
import type { NoisiestMonitorStats } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "fast_auto_resolved_count": null,
  "flap_count": null,
  "incident_count": null,
  "monitor_id": null,
  "name": null,
  "suggestions": null,
} satisfies NoisiestMonitorStats

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as NoisiestMonitorStats
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


