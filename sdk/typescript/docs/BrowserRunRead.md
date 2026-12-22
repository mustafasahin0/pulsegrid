
# BrowserRunRead

One browser-service execution (V18).  The screenshot blob is never serialized here — ``screenshot_available`` tells the UI to offer the authenticated screenshot endpoint instead.

## Properties

Name | Type
------------ | -------------
`error_message` | string
`id` | number
`monitor_id` | number
`ran_at` | Date
`screenshot_available` | boolean
`status` | string
`step_results` | [Array&lt;BrowserStepResult&gt;](BrowserStepResult.md)
`total_duration_ms` | number

## Example

```typescript
import type { BrowserRunRead } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "error_message": null,
  "id": null,
  "monitor_id": null,
  "ran_at": null,
  "screenshot_available": null,
  "status": null,
  "step_results": null,
  "total_duration_ms": null,
} satisfies BrowserRunRead

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as BrowserRunRead
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


