
# SlaReport


## Properties

Name | Type
------------ | -------------
`days` | number
`generated_at` | Date
`monitors` | [Array&lt;SlaMonitorRow&gt;](SlaMonitorRow.md)
`org_name` | string
`org_slug` | string
`summary` | [SlaSummary](SlaSummary.md)

## Example

```typescript
import type { SlaReport } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "days": null,
  "generated_at": null,
  "monitors": null,
  "org_name": null,
  "org_slug": null,
  "summary": null,
} satisfies SlaReport

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as SlaReport
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


