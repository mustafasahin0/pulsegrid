
# WebhookSecret

Full signing secret, fetched on demand for the copy button (V5.3).

## Properties

Name | Type
------------ | -------------
`secret` | string

## Example

```typescript
import type { WebhookSecret } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "secret": null,
} satisfies WebhookSecret

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as WebhookSecret
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


