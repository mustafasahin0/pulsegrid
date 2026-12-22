
# IncidentTemplateRead


## Properties

Name | Type
------------ | -------------
`created_at` | Date
`created_by_id` | number
`default_message` | string
`default_runbook_id` | number
`default_severity` | string
`default_title` | string
`id` | number
`is_public` | boolean
`name` | string
`org_id` | number
`slug` | string

## Example

```typescript
import type { IncidentTemplateRead } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "created_at": null,
  "created_by_id": null,
  "default_message": null,
  "default_runbook_id": null,
  "default_severity": null,
  "default_title": null,
  "id": null,
  "is_public": null,
  "name": null,
  "org_id": null,
  "slug": null,
} satisfies IncidentTemplateRead

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as IncidentTemplateRead
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


