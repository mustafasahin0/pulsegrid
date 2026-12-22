
# PushSubscriptionCreate

Browser Web Push subscription keys, as returned by PushManager.  ``endpoint`` must be an https:// URL (validated against SSRF rules); ``p256dh`` must decode to a 65-byte uncompressed P-256 point and ``auth`` to at least 16 bytes. ``auth`` is encrypted at rest and never returned by any read.

## Properties

Name | Type
------------ | -------------
`auth` | string
`endpoint` | string
`p256dh` | string

## Example

```typescript
import type { PushSubscriptionCreate } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "auth": null,
  "endpoint": null,
  "p256dh": null,
} satisfies PushSubscriptionCreate

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as PushSubscriptionCreate
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


