
# EscalationStepRead


## Properties

Name | Type
------------ | -------------
`alert_channel_id` | number
`delay_minutes` | number
`id` | number
`policy_id` | number
`step_order` | number

## Example

```typescript
import type { EscalationStepRead } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "alert_channel_id": null,
  "delay_minutes": null,
  "id": null,
  "policy_id": null,
  "step_order": null,
} satisfies EscalationStepRead

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as EscalationStepRead
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


