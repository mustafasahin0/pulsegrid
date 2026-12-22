
# StatusSubscriberSubscribeRequest

Channel-aware subscribe payload for the public status page (V6.3).  ``endpoint`` is an email address for ``channel=\'email\'`` (normalized to lowercase) or an http(s) URL for ``channel=\'webhook\'``.

## Properties

Name | Type
------------ | -------------
`channel` | string
`endpoint` | string

## Example

```typescript
import type { StatusSubscriberSubscribeRequest } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "channel": null,
  "endpoint": null,
} satisfies StatusSubscriberSubscribeRequest

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as StatusSubscriberSubscribeRequest
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


