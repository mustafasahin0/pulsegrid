
# RemediationTestResult

Outcome of ``POST /remediation-actions/{id}/test`` (V12.1).

## Properties

Name | Type
------------ | -------------
`duration_ms` | number
`error` | string
`status_code` | number
`success` | boolean

## Example

```typescript
import type { RemediationTestResult } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "duration_ms": null,
  "error": null,
  "status_code": null,
  "success": null,
} satisfies RemediationTestResult

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as RemediationTestResult
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


