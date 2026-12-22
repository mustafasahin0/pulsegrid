
# RemediationActionPatchRequest


## Properties

Name | Type
------------ | -------------
`body_template` | string
`cooldown_seconds` | number
`enabled` | boolean
`headers` | { [key: string]: string; }
`method` | string
`monitor_id` | number
`name` | string
`url` | string

## Example

```typescript
import type { RemediationActionPatchRequest } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "body_template": null,
  "cooldown_seconds": null,
  "enabled": null,
  "headers": null,
  "method": null,
  "monitor_id": null,
  "name": null,
  "url": null,
} satisfies RemediationActionPatchRequest

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as RemediationActionPatchRequest
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


