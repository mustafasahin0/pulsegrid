
# OidcLinkRead


## Properties

Name | Type
------------ | -------------
`display_name` | string
`issuer` | string
`linked_at` | Date
`provider_id` | number
`provider_slug` | string

## Example

```typescript
import type { OidcLinkRead } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "display_name": null,
  "issuer": null,
  "linked_at": null,
  "provider_id": null,
  "provider_slug": null,
} satisfies OidcLinkRead

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as OidcLinkRead
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


