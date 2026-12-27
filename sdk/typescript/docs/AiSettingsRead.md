
# AiSettingsRead


## Properties

Name | Type
------------ | -------------
`ai_first_ui` | boolean
`ai_first_ui_global` | boolean
`autonomy` | string
`base_url` | string
`configured` | boolean
`created_at` | Date
`enabled` | boolean
`has_byok_key` | boolean
`model` | string
`org_id` | number
`platform_configured` | boolean
`updated_at` | Date

## Example

```typescript
import type { AiSettingsRead } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "ai_first_ui": null,
  "ai_first_ui_global": null,
  "autonomy": null,
  "base_url": null,
  "configured": null,
  "created_at": null,
  "enabled": null,
  "has_byok_key": null,
  "model": null,
  "org_id": null,
  "platform_configured": null,
  "updated_at": null,
} satisfies AiSettingsRead

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as AiSettingsRead
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


