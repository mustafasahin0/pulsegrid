
# RemediationActionRow


## Properties

Name | Type
------------ | -------------
`action_type` | string
`body_template` | string
`cooldown_seconds` | number
`created_at` | Date
`enabled` | boolean
`headers` | string
`id` | number
`method` | string
`monitor_id` | number
`name` | string
`org_id` | number
`trigger` | string
`url` | string

## Example

```typescript
import type { RemediationActionRow } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "action_type": null,
  "body_template": null,
  "cooldown_seconds": null,
  "created_at": null,
  "enabled": null,
  "headers": null,
  "id": null,
  "method": null,
  "monitor_id": null,
  "name": null,
  "org_id": null,
  "trigger": null,
  "url": null,
} satisfies RemediationActionRow

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as RemediationActionRow
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


