
# MfaStepUpRequest

Disable + backup-code regeneration: current password and factor.

## Properties

Name | Type
------------ | -------------
`code` | string
`password` | string

## Example

```typescript
import type { MfaStepUpRequest } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "code": null,
  "password": null,
} satisfies MfaStepUpRequest

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as MfaStepUpRequest
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


