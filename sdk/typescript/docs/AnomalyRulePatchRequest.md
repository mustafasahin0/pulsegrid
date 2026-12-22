
# AnomalyRulePatchRequest

Partial update — every column is NOT NULL, so an explicit null on any field is a 422.

## Properties

Name | Type
------------ | -------------
`baseline_window_hours` | number
`is_active` | boolean
`metric` | string
`z_score_threshold` | number

## Example

```typescript
import type { AnomalyRulePatchRequest } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "baseline_window_hours": null,
  "is_active": null,
  "metric": null,
  "z_score_threshold": null,
} satisfies AnomalyRulePatchRequest

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as AnomalyRulePatchRequest
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


