
# OidcLoginChallengeResponse


## Properties

Name | Type
------------ | -------------
`challenge_token` | string
`expires_in` | number
`status` | string

## Example

```typescript
import type { OidcLoginChallengeResponse } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "challenge_token": null,
  "expires_in": null,
  "status": null,
} satisfies OidcLoginChallengeResponse

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as OidcLoginChallengeResponse
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


