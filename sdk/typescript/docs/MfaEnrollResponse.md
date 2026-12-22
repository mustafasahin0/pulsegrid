
# MfaEnrollResponse

Show once — only from POST /mfa/enroll.

## Properties

Name | Type
------------ | -------------
`otpauth_uri` | string
`secret` | string

## Example

```typescript
import type { MfaEnrollResponse } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "otpauth_uri": null,
  "secret": null,
} satisfies MfaEnrollResponse

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as MfaEnrollResponse
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


