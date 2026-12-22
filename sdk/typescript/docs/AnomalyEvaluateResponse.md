
# AnomalyEvaluateResponse


## Properties

Name | Type
------------ | -------------
`events` | [Array&lt;AnomalyEventRead&gt;](AnomalyEventRead.md)
`monitor_id` | number
`results` | [Array&lt;AnomalyEvaluationResult&gt;](AnomalyEvaluationResult.md)

## Example

```typescript
import type { AnomalyEvaluateResponse } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "events": null,
  "monitor_id": null,
  "results": null,
} satisfies AnomalyEvaluateResponse

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as AnomalyEvaluateResponse
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


