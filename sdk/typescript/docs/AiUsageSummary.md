
# AiUsageSummary


## Properties

Name | Type
------------ | -------------
`fallback_runs` | number
`last_run_at` | Date
`org_id` | number
`total_completion_tokens` | number
`total_cost_estimate` | number
`total_prompt_tokens` | number
`total_runs` | number
`total_tokens` | number

## Example

```typescript
import type { AiUsageSummary } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "fallback_runs": null,
  "last_run_at": null,
  "org_id": null,
  "total_completion_tokens": null,
  "total_cost_estimate": null,
  "total_prompt_tokens": null,
  "total_runs": null,
  "total_tokens": null,
} satisfies AiUsageSummary

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as AiUsageSummary
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


