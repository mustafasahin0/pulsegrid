
# ChaosDrillSummary

Org-wide drill statistics.  ``pass_rate`` is the percent of *completed* drills that passed (rounded to one decimal), or ``None`` when nothing has completed yet — no data, not a zero percent pass rate.

## Properties

Name | Type
------------ | -------------
`completed` | number
`failed` | number
`pass_rate` | number
`passed` | number
`planned` | number
`running` | number
`total` | number

## Example

```typescript
import type { ChaosDrillSummary } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "completed": null,
  "failed": null,
  "pass_rate": null,
  "passed": null,
  "planned": null,
  "running": null,
  "total": null,
} satisfies ChaosDrillSummary

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as ChaosDrillSummary
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


