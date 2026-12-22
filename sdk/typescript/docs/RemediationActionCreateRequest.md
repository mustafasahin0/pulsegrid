
# RemediationActionCreateRequest


## Properties

Name | Type
------------ | -------------
`action_type` | string
`body_template` | string
`cooldown_seconds` | number
`enabled` | boolean
`headers` | { [key: string]: string; }
`method` | string
`monitor_id` | number
`name` | string
`trigger` | string
`url` | string

## Example

```typescript
import type { RemediationActionCreateRequest } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "action_type": null,
  "body_template": null,
  "cooldown_seconds": null,
  "enabled": null,
  "headers": null,
  "method": null,
  "monitor_id": null,
  "name": null,
  "trigger": null,
  "url": null,
} satisfies RemediationActionCreateRequest

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as RemediationActionCreateRequest
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


