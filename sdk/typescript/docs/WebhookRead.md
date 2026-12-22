
# WebhookRead


## Properties

Name | Type
------------ | -------------
`created_at` | Date
`events` | Array&lt;string&gt;
`id` | number
`is_active` | boolean
`max_attempts` | number
`name` | string
`org_id` | number
`secret_hint` | string
`url` | string

## Example

```typescript
import type { WebhookRead } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "created_at": null,
  "events": null,
  "id": null,
  "is_active": null,
  "max_attempts": null,
  "name": null,
  "org_id": null,
  "secret_hint": null,
  "url": null,
} satisfies WebhookRead

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as WebhookRead
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


