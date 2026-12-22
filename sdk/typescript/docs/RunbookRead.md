
# RunbookRead

Runbook as returned by the API (``steps`` reads the model property).

## Properties

Name | Type
------------ | -------------
`auto_attach` | boolean
`created_at` | Date
`created_by_id` | number
`description` | string
`id` | number
`name` | string
`org_id` | number
`slug` | string
`steps` | [Array&lt;RunbookStep&gt;](RunbookStep.md)
`trigger_monitor_id` | number
`updated_at` | Date

## Example

```typescript
import type { RunbookRead } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "auto_attach": null,
  "created_at": null,
  "created_by_id": null,
  "description": null,
  "id": null,
  "name": null,
  "org_id": null,
  "slug": null,
  "steps": null,
  "trigger_monitor_id": null,
  "updated_at": null,
} satisfies RunbookRead

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as RunbookRead
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


