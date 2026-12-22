
# ChaosDrillCompleteRequest

Verdict recorded when a running drill is completed.

## Properties

Name | Type
------------ | -------------
`outcome_notes` | string
`passed` | boolean

## Example

```typescript
import type { ChaosDrillCompleteRequest } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "outcome_notes": null,
  "passed": null,
} satisfies ChaosDrillCompleteRequest

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as ChaosDrillCompleteRequest
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


