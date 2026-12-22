
# PushSubscriptionRead

One of the caller\'s push subscriptions (key material withheld).

## Properties

Name | Type
------------ | -------------
`created_at` | Date
`endpoint_host` | string
`id` | number
`last_used_at` | Date

## Example

```typescript
import type { PushSubscriptionRead } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "created_at": null,
  "endpoint_host": null,
  "id": null,
  "last_used_at": null,
} satisfies PushSubscriptionRead

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as PushSubscriptionRead
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


