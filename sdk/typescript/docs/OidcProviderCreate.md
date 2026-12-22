
# OidcProviderCreate


## Properties

Name | Type
------------ | -------------
`client_id` | string
`client_secret` | string
`display_name` | string
`issuer_url` | string
`scopes` | string
`slug` | string

## Example

```typescript
import type { OidcProviderCreate } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "client_id": null,
  "client_secret": null,
  "display_name": null,
  "issuer_url": null,
  "scopes": null,
  "slug": null,
} satisfies OidcProviderCreate

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as OidcProviderCreate
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


