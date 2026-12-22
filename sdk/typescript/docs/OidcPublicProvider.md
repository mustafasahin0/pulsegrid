
# OidcPublicProvider

Unauthenticated login-page listing: enabled providers only.

## Properties

Name | Type
------------ | -------------
`display_name` | string
`org_slug` | string
`provider_slug` | string

## Example

```typescript
import type { OidcPublicProvider } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "display_name": null,
  "org_slug": null,
  "provider_slug": null,
} satisfies OidcPublicProvider

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as OidcPublicProvider
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


