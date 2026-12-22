
# OidcProviderCreateResponse

Create (and rotation) response — the ONLY form carrying the secret.  ``client_secret`` is returned exactly once, here. Subsequent reads omit it entirely; only ``has_client_secret`` is exposed.

## Properties

Name | Type
------------ | -------------
`client_id` | string
`client_secret` | string
`created_at` | Date
`discovery_verified_at` | Date
`display_name` | string
`enabled` | boolean
`has_client_secret` | boolean
`id` | number
`issuer_url` | string
`org_id` | number
`scopes` | string
`slug` | string
`updated_at` | Date

## Example

```typescript
import type { OidcProviderCreateResponse } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "client_id": null,
  "client_secret": null,
  "created_at": null,
  "discovery_verified_at": null,
  "display_name": null,
  "enabled": null,
  "has_client_secret": null,
  "id": null,
  "issuer_url": null,
  "org_id": null,
  "scopes": null,
  "slug": null,
  "updated_at": null,
} satisfies OidcProviderCreateResponse

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as OidcProviderCreateResponse
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


