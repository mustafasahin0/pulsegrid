
# CopilotCommandRead


## Properties

Name | Type
------------ | -------------
`created_at` | Date
`created_by` | number
`draft` | any
`expires_at` | Date
`fallback` | boolean
`fallback_reason` | string
`hint` | string
`id` | string
`kind` | string
`org_id` | number
`prompt` | string
`status` | string
`updated_at` | Date

## Example

```typescript
import type { CopilotCommandRead } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "created_at": null,
  "created_by": null,
  "draft": null,
  "expires_at": null,
  "fallback": null,
  "fallback_reason": null,
  "hint": null,
  "id": null,
  "kind": null,
  "org_id": null,
  "prompt": null,
  "status": null,
  "updated_at": null,
} satisfies CopilotCommandRead

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as CopilotCommandRead
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


