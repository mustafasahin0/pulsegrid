
# BrowserStepResult

One executed browser step\'s outcome (V18).  Deliberately excludes selectors, fill values and expected text so run history can never echo secrets back to readers.

## Properties

Name | Type
------------ | -------------
`action` | string
`duration_ms` | number
`error` | string
`name` | string
`status` | string

## Example

```typescript
import type { BrowserStepResult } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "action": null,
  "duration_ms": null,
  "error": null,
  "name": null,
  "status": null,
} satisfies BrowserStepResult

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as BrowserStepResult
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


