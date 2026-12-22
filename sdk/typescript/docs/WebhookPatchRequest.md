
# WebhookPatchRequest

Partial update — omitted fields are untouched.  Only ``url`` and ``is_active`` are NOT NULL columns and so reject an explicit ``null`` (#133). The others are deliberately nullable and stay clearable: ``name`` (a nullable column), ``events`` (``events_json`` NULL means \"subscribed to every event\" — the pre-V5.3 dispatch behaviour, and the way a caller unsubscribes from everything), and ``max_attempts`` (the router pops an explicit null as \"leave unchanged\" rather than rejecting it).

## Properties

Name | Type
------------ | -------------
`events` | Array&lt;string&gt;
`is_active` | boolean
`max_attempts` | number
`name` | string
`url` | string

## Example

```typescript
import type { WebhookPatchRequest } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "events": null,
  "is_active": null,
  "max_attempts": null,
  "name": null,
  "url": null,
} satisfies WebhookPatchRequest

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as WebhookPatchRequest
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


