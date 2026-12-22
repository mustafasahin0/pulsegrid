
# EscalationStepCreate

One rung of a policy: notify *alert_channel_id* after *delay_minutes*.

## Properties

Name | Type
------------ | -------------
`alert_channel_id` | number
`delay_minutes` | number

## Example

```typescript
import type { EscalationStepCreate } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "alert_channel_id": null,
  "delay_minutes": null,
} satisfies EscalationStepCreate

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as EscalationStepCreate
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


