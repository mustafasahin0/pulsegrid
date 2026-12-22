
# StatusPageResponse


## Properties

Name | Type
------------ | -------------
`announcement_banner` | string
`brand_color` | string
`generated_at` | Date
`logo_url` | string
`monitors` | [Array&lt;StatusMonitor&gt;](StatusMonitor.md)
`open_incidents` | [Array&lt;StatusIncident&gt;](StatusIncident.md)
`org_name` | string
`org_slug` | string
`postmortems` | [Array&lt;StatusPostmortem&gt;](StatusPostmortem.md)
`recent_checks` | [Array&lt;StatusCheck&gt;](StatusCheck.md)
`recently_resolved_incidents` | [Array&lt;StatusIncident&gt;](StatusIncident.md)
`truncated` | boolean
`upcoming_maintenance` | [Array&lt;StatusUpcomingMaintenance&gt;](StatusUpcomingMaintenance.md)

## Example

```typescript
import type { StatusPageResponse } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "announcement_banner": null,
  "brand_color": null,
  "generated_at": null,
  "logo_url": null,
  "monitors": null,
  "open_incidents": null,
  "org_name": null,
  "org_slug": null,
  "postmortems": null,
  "recent_checks": null,
  "recently_resolved_incidents": null,
  "truncated": null,
  "upcoming_maintenance": null,
} satisfies StatusPageResponse

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as StatusPageResponse
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


