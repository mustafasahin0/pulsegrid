
# DeploymentCorrelateResponse

Deployments that could have caused an incident.  ``deployments`` are the org\'s deployments that landed within ``window_minutes`` before the incident started — narrowed to the incident\'s services (plus org-wide, service-less deployments) when the incident\'s monitor belongs to catalog services.

## Properties

Name | Type
------------ | -------------
`deployments` | [Array&lt;DeploymentRead&gt;](DeploymentRead.md)
`incident_id` | number
`incident_started_at` | Date
`incident_title` | string
`window_minutes` | number
`window_start` | Date

## Example

```typescript
import type { DeploymentCorrelateResponse } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "deployments": null,
  "incident_id": null,
  "incident_started_at": null,
  "incident_title": null,
  "window_minutes": null,
  "window_start": null,
} satisfies DeploymentCorrelateResponse

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as DeploymentCorrelateResponse
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


