
# StatusSubscriberRead

Subscriber as shown in the dashboard — never carries the token.

## Properties

Name | Type
------------ | -------------
`channel` | string
`created_at` | Date
`endpoint` | string
`id` | number
`is_active` | boolean
`org_id` | number

## Example

```typescript
import type { StatusSubscriberRead } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "channel": null,
  "created_at": null,
  "endpoint": null,
  "id": null,
  "is_active": null,
  "org_id": null,
} satisfies StatusSubscriberRead

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as StatusSubscriberRead
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


