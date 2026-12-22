
# AlertChannelTestResult

Result of POST /alert-channels/{id}/test — mirrors WebhookTestResult.  A test fires one *real* trigger against PagerDuty/Opsgenie (single attempt, no retry scheduling); ``delivered``/``status_code`` report that attempt, and ``error`` is a generic reason when nothing was attempted (invalid channel configuration).

## Properties

Name | Type
------------ | -------------
`delivered` | boolean
`error` | string
`status_code` | number

## Example

```typescript
import type { AlertChannelTestResult } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "delivered": null,
  "error": null,
  "status_code": null,
} satisfies AlertChannelTestResult

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as AlertChannelTestResult
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


