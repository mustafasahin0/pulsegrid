
# AiRunRead


## Properties

Name | Type
------------ | -------------
`completion_tokens` | number
`cost_estimate` | number
`created_at` | Date
`fallback_reason` | string
`id` | number
`kind` | string
`model` | string
`org_id` | number
`prompt_tokens` | number
`total_tokens` | number

## Example

```typescript
import type { AiRunRead } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "completion_tokens": null,
  "cost_estimate": null,
  "created_at": null,
  "fallback_reason": null,
  "id": null,
  "kind": null,
  "model": null,
  "org_id": null,
  "prompt_tokens": null,
  "total_tokens": null,
} satisfies AiRunRead

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as AiRunRead
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


