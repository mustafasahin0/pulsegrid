
# OidcProviderUpdate

Partial update. ``slug`` is immutable (authorize URLs embed it).  ``client_secret`` omitted keeps the stored value; a new value rotates it. Submitting the masked sentinel (``********``) is rejected 422.

## Properties

Name | Type
------------ | -------------
`client_id` | string
`client_secret` | string
`display_name` | string
`enabled` | boolean
`issuer_url` | string
`scopes` | string

## Example

```typescript
import type { OidcProviderUpdate } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "client_id": null,
  "client_secret": null,
  "display_name": null,
  "enabled": null,
  "issuer_url": null,
  "scopes": null,
} satisfies OidcProviderUpdate

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as OidcProviderUpdate
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


