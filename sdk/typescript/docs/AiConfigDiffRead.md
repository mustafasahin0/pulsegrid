
# AiConfigDiffRead


## Properties

Name | Type
------------ | -------------
`changes` | any
`created_at` | Date
`created_by` | number
`expires_at` | Date
`fallback` | boolean
`fallback_reason` | string
`hint` | string
`id` | number
`org_id` | number
`preview` | [Array&lt;DiffPreviewEntry&gt;](DiffPreviewEntry.md)
`prompt` | string
`status` | string
`updated_at` | Date

## Example

```typescript
import type { AiConfigDiffRead } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "changes": null,
  "created_at": null,
  "created_by": null,
  "expires_at": null,
  "fallback": null,
  "fallback_reason": null,
  "hint": null,
  "id": null,
  "org_id": null,
  "preview": null,
  "prompt": null,
  "status": null,
  "updated_at": null,
} satisfies AiConfigDiffRead

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as AiConfigDiffRead
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


