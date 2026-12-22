
# ResponseLoginApiV1AuthLoginPost


## Properties

Name | Type
------------ | -------------
`access_token` | string
`refresh_token` | string
`token_type` | string
`challenge_token` | string
`expires_in` | number
`mfa_required` | boolean

## Example

```typescript
import type { ResponseLoginApiV1AuthLoginPost } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "access_token": null,
  "refresh_token": null,
  "token_type": null,
  "challenge_token": null,
  "expires_in": null,
  "mfa_required": null,
} satisfies ResponseLoginApiV1AuthLoginPost

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as ResponseLoginApiV1AuthLoginPost
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


