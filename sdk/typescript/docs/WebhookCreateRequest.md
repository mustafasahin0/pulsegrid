
# WebhookCreateRequest


## Properties

Name | Type
------------ | -------------
`events` | Array&lt;string&gt;
`is_active` | boolean
`max_attempts` | number
`name` | string
`secret` | string
`url` | string

## Example

```typescript
import type { WebhookCreateRequest } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "events": null,
  "is_active": null,
  "max_attempts": null,
  "name": null,
  "secret": null,
  "url": null,
} satisfies WebhookCreateRequest

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as WebhookCreateRequest
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


