
# AnomalyEvaluationResult

Outcome of evaluating one rule. Baseline statistics are None when the window held fewer than two samples (nothing to compare against).

## Properties

Name | Type
------------ | -------------
`baseline_mean` | number
`baseline_stddev` | number
`event` | [AnomalyEventRead](AnomalyEventRead.md)
`is_anomaly` | boolean
`metric` | string
`monitor_id` | number
`observed_value` | number
`rule_id` | number
`sample_count` | number
`z_score` | number
`z_score_threshold` | number

## Example

```typescript
import type { AnomalyEvaluationResult } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "baseline_mean": null,
  "baseline_stddev": null,
  "event": null,
  "is_anomaly": null,
  "metric": null,
  "monitor_id": null,
  "observed_value": null,
  "rule_id": null,
  "sample_count": null,
  "z_score": null,
  "z_score_threshold": null,
} satisfies AnomalyEvaluationResult

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as AnomalyEvaluationResult
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


