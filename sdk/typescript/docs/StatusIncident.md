
# StatusIncident

One incident on the main public status page.  ``monitor_id``/``monitor_name`` are null for heartbeat incidents (V4.1), which carry a heartbeat instead — ``heartbeat_name`` then holds the resolved display name (null only if the heartbeat row is gone or the incident carries neither source id). Mirrors ``StatusArchiveIncident``.

## Properties

Name | Type
------------ | -------------
`heartbeat_name` | string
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
import type { StatusIncident } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "heartbeat_name": null,
  "id": null,
  "monitor_id": null,
  "monitor_name": null,
  "resolved_at": null,
  "severity": null,
  "started_at": null,
  "status": null,
  "title": null,
  "updates": null,
} satisfies StatusIncident

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as StatusIncident
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


