
# AnomalyEvaluateRequest

Optional evaluation body: an explicit observed value (defaults to the monitor\'s latest recorded latency) and/or a single rule to run.

## Properties

Name | Type
------------ | -------------
`observed_value` | number
`rule_id` | number

## Example

```typescript
import type { AnomalyEvaluateRequest } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "observed_value": null,
  "rule_id": null,
} satisfies AnomalyEvaluateRequest

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as AnomalyEvaluateRequest
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


