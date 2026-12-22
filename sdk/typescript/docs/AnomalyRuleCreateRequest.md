
# AnomalyRuleCreateRequest


## Properties

Name | Type
------------ | -------------
`baseline_window_hours` | number
`metric` | string
`monitor_id` | number
`z_score_threshold` | number

## Example

```typescript
import type { AnomalyRuleCreateRequest } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "baseline_window_hours": null,
  "metric": null,
  "monitor_id": null,
  "z_score_threshold": null,
} satisfies AnomalyRuleCreateRequest

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as AnomalyRuleCreateRequest
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


