
# LoginChallengeResponse

Password verified, second factor still required (no tokens issued).

## Properties

Name | Type
------------ | -------------
`challenge_token` | string
`expires_in` | number
`mfa_required` | boolean

## Example

```typescript
import type { LoginChallengeResponse } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "challenge_token": null,
  "expires_in": null,
  "mfa_required": null,
} satisfies LoginChallengeResponse

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as LoginChallengeResponse
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


