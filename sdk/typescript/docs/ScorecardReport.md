
# ScorecardReport

``GET /scorecards`` — per-service weekly scores for an org.  ``weights`` echoes the component weighting (uptime 40, error budget 25, MTTR 20, incident count 15) so clients can display the formula without hardcoding it. ``scorecards`` is ordered by group name, Ungrouped last; groups without monitors are omitted entirely.

## Properties

Name | Type
------------ | -------------
`generated_at` | Date
`scorecards` | [Array&lt;ServiceScorecardRead&gt;](ServiceScorecardRead.md)
`weeks` | number
`weights` | { [key: string]: number; }
`window_start` | Date

## Example

```typescript
import type { ScorecardReport } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "generated_at": null,
  "scorecards": null,
  "weeks": null,
  "weights": null,
  "window_start": null,
} satisfies ScorecardReport

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as ScorecardReport
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


