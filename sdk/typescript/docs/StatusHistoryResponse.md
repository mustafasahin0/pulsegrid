
# StatusHistoryResponse

GET /public/status/{slug}/history — incidents grouped by month.  Only months with at least one incident are returned, newest month first. ``window_start`` is the first day of the oldest month in the requested window (incidents older than that are excluded).

## Properties

Name | Type
------------ | -------------
`brand_color` | string
`generated_at` | Date
`months` | [Array&lt;StatusArchiveMonth&gt;](StatusArchiveMonth.md)
`months_returned` | number
`org_name` | string
`org_slug` | string
`truncated` | boolean
`window_start` | string

## Example

```typescript
import type { StatusHistoryResponse } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "brand_color": null,
  "generated_at": null,
  "months": null,
  "months_returned": null,
  "org_name": null,
  "org_slug": null,
  "truncated": null,
  "window_start": null,
} satisfies StatusHistoryResponse

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as StatusHistoryResponse
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


