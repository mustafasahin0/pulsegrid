
# IncidentTemplatePatchRequest

Partial update — only the provided fields change.  ``default_message`` and ``default_runbook_id`` are nullable columns, so an explicit ``null`` clears them. Every other column is NOT NULL, so an explicit ``null`` is rejected (toggling means sending ``false``/``true``).

## Properties

Name | Type
------------ | -------------
`default_message` | string
`default_runbook_id` | number
`default_severity` | string
`default_title` | string
`is_public` | boolean
`name` | string
`slug` | string

## Example

```typescript
import type { IncidentTemplatePatchRequest } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "default_message": null,
  "default_runbook_id": null,
  "default_severity": null,
  "default_title": null,
  "is_public": null,
  "name": null,
  "slug": null,
} satisfies IncidentTemplatePatchRequest

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as IncidentTemplatePatchRequest
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


