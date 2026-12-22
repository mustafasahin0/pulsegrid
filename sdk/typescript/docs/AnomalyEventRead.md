
# AnomalyEventRead


## Properties

Name | Type
------------ | -------------
`baseline_mean` | number
`baseline_stddev` | number
`detected_at` | Date
`id` | number
`monitor_id` | number
`observed_value` | number
`org_id` | number
`rule_id` | number
`status` | string
`z_score` | number

## Example

```typescript
import type { AnomalyEventRead } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "baseline_mean": null,
  "baseline_stddev": null,
  "detected_at": null,
  "id": null,
  "monitor_id": null,
  "observed_value": null,
  "org_id": null,
  "rule_id": null,
  "status": null,
  "z_score": null,
} satisfies AnomalyEventRead

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as AnomalyEventRead
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


