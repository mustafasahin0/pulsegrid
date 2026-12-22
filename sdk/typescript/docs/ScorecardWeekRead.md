
# ScorecardWeekRead

One 7-day bucket inside a scorecard (oldest -> newest order).  A week with no checks and no incidents is \"no data\": every computed field is None while the counts stay at 0, so the weeks array always has exactly ``weeks`` entries and the sparkline can show the gap.

## Properties

Name | Type
------------ | -------------
`checks_down` | number
`checks_total` | number
`error_budget_remaining_pct` | number
`grade` | string
`incident_count` | number
`mttr_minutes` | number
`score` | number
`uptime_pct` | number
`week_end` | Date
`week_start` | Date

## Example

```typescript
import type { ScorecardWeekRead } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "checks_down": null,
  "checks_total": null,
  "error_budget_remaining_pct": null,
  "grade": null,
  "incident_count": null,
  "mttr_minutes": null,
  "score": null,
  "uptime_pct": null,
  "week_end": null,
  "week_start": null,
} satisfies ScorecardWeekRead

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as ScorecardWeekRead
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


