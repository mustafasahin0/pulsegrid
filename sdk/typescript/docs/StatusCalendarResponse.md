
# StatusCalendarResponse

GET /public/status/{slug}/calendar — per-day uptime per component.

## Properties

Name | Type
------------ | -------------
`brand_color` | string
`components` | [Array&lt;StatusCalendarComponent&gt;](StatusCalendarComponent.md)
`days` | number
`generated_at` | Date
`org_name` | string
`org_slug` | string
`window_end` | string
`window_start` | string

## Example

```typescript
import type { StatusCalendarResponse } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "brand_color": null,
  "components": null,
  "days": null,
  "generated_at": null,
  "org_name": null,
  "org_slug": null,
  "window_end": null,
  "window_start": null,
} satisfies StatusCalendarResponse

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as StatusCalendarResponse
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


