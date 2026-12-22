
# ServiceScorecardRead

Weekly scorecard for one monitor group (or the Ungrouped bucket).  ``group_id`` is None for the synthetic Ungrouped row; ``color`` is the group\'s display color (None for Ungrouped). ``current_*`` mirror the newest week; ``trend_delta`` is current - previous week (None when either is missing, e.g. weeks=1 or a no-data previous week).

## Properties

Name | Type
------------ | -------------
`color` | string
`current_grade` | string
`current_score` | number
`group_id` | number
`monitor_count` | number
`name` | string
`trend_delta` | number
`weeks` | [Array&lt;ScorecardWeekRead&gt;](ScorecardWeekRead.md)

## Example

```typescript
import type { ServiceScorecardRead } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "color": null,
  "current_grade": null,
  "current_score": null,
  "group_id": null,
  "monitor_count": null,
  "name": null,
  "trend_delta": null,
  "weeks": null,
} satisfies ServiceScorecardRead

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as ServiceScorecardRead
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


