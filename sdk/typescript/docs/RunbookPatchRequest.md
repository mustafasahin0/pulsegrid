
# RunbookPatchRequest

Partial update — only the fields present in the payload change.  ``description`` and ``trigger_monitor_id`` can be cleared with null; ``slug`` cannot (NOT NULL). ``steps`` replaces the whole checklist.

## Properties

Name | Type
------------ | -------------
`auto_attach` | boolean
`description` | string
`name` | string
`slug` | string
`steps` | [Array&lt;RunbookStep&gt;](RunbookStep.md)
`trigger_monitor_id` | number

## Example

```typescript
import type { RunbookPatchRequest } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "auto_attach": null,
  "description": null,
  "name": null,
  "slug": null,
  "steps": null,
  "trigger_monitor_id": null,
} satisfies RunbookPatchRequest

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as RunbookPatchRequest
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


