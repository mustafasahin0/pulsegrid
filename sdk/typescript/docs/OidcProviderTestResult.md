
# OidcProviderTestResult

Discovery-test result. A failed test is a result (HTTP 200), not an error; ``error`` is a sanitized reason enum, never a URL/body.

## Properties

Name | Type
------------ | -------------
`authorization_endpoint_present` | boolean
`discovery_verified_at` | Date
`error` | string
`issuer` | string
`jwks_uri_present` | boolean
`ok` | boolean
`token_endpoint_present` | boolean

## Example

```typescript
import type { OidcProviderTestResult } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "authorization_endpoint_present": null,
  "discovery_verified_at": null,
  "error": null,
  "issuer": null,
  "jwks_uri_present": null,
  "ok": null,
  "token_endpoint_present": null,
} satisfies OidcProviderTestResult

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as OidcProviderTestResult
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


