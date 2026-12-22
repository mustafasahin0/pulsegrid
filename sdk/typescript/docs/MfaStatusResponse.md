
# MfaStatusResponse


## Properties

Name | Type
------------ | -------------
`backup_codes_remaining` | number
`confirmed_at` | Date
`mfa_enabled` | boolean

## Example

```typescript
import type { MfaStatusResponse } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "backup_codes_remaining": null,
  "confirmed_at": null,
  "mfa_enabled": null,
} satisfies MfaStatusResponse

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as MfaStatusResponse
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


