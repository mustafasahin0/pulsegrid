
# VapidPublicKey

The deployment\'s VAPID public key, for PushManager.subscribe.

## Properties

Name | Type
------------ | -------------
`public_key` | string

## Example

```typescript
import type { VapidPublicKey } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "public_key": null,
} satisfies VapidPublicKey

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as VapidPublicKey
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


