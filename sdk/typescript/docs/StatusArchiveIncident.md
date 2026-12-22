
# StatusArchiveIncident

One incident in the public history archive.  Only ``is_public`` timeline updates travel with it — internal notes never leave the API. ``monitor_id``/``monitor_name`` are null for heartbeat incidents (V4.1), which carry a heartbeat instead.

## Properties

Name | Type
------------ | -------------
`id` | number
`monitor_id` | number
`monitor_name` | string
`resolved_at` | Date
`severity` | string
`started_at` | Date
`status` | string
`title` | string
`updates` | [Array&lt;StatusIncidentUpdate&gt;](StatusIncidentUpdate.md)

## Example

```typescript
import type { StatusArchiveIncident } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "id": null,
  "monitor_id": null,
  "monitor_name": null,
  "resolved_at": null,
  "severity": null,
  "started_at": null,
  "status": null,
  "title": null,
  "updates": null,
} satisfies StatusArchiveIncident

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as StatusArchiveIncident
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


