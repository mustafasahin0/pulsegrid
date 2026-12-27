
# LoginResponse

Login response: `TokenPair` or `LoginChallengeResponse`, mirroring the Python union — challenge responses carry `mfa_required: true`.

## Properties

Name | Type
------------ | -------------
`challenge_token` | string
`expires_in` | number
`mfa_required` | boolean
`access_token` | string
`refresh_token` | string
`token_type` | string

## Example

```typescript
import type { LoginResponse } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "challenge_token": null,
  "expires_in": null,
  "mfa_required": null,
  "access_token": null,
  "refresh_token": null,
  "token_type": null,
} satisfies LoginResponse

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as LoginResponse
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


