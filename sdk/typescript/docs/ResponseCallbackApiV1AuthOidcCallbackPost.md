
# ResponseCallbackApiV1AuthOidcCallbackPost


## Properties

Name | Type
------------ | -------------
`access_token` | string
`refresh_token` | string
`status` | string
`token_type` | string
`expires_in` | number
`link_token` | string
`challenge_token` | string

## Example

```typescript
import type { ResponseCallbackApiV1AuthOidcCallbackPost } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "access_token": null,
  "refresh_token": null,
  "status": null,
  "token_type": null,
  "expires_in": null,
  "link_token": null,
  "challenge_token": null,
} satisfies ResponseCallbackApiV1AuthOidcCallbackPost

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as ResponseCallbackApiV1AuthOidcCallbackPost
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


