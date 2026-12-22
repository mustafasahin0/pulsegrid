
# ActionItemSummary

``GET /action-items/summary`` — org-wide counters.  ``overdue`` counts items whose ``due_date`` is before today and whose status is not ``done``; buckets are not mutually exclusive (an open item past its due date counts in both ``open`` and ``overdue``), but done items are never overdue.

## Properties

Name | Type
------------ | -------------
`done` | number
`in_progress` | number
`open` | number
`overdue` | number

## Example

```typescript
import type { ActionItemSummary } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "done": null,
  "in_progress": null,
  "open": null,
  "overdue": null,
} satisfies ActionItemSummary

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as ActionItemSummary
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


