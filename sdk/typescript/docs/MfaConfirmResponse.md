
# MfaConfirmResponse


## Properties

Name | Type
------------ | -------------
`backup_codes` | Array&lt;string&gt;
`mfa_enabled` | boolean

## Example

```typescript
import type { MfaConfirmResponse } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "backup_codes": null,
  "mfa_enabled": null,
} satisfies MfaConfirmResponse

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as MfaConfirmResponse
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


