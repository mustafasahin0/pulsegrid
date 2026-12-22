
# MaintenanceCalendarEvent

One maintenance occurrence on the dashboard calendar (V13.3).  ``id`` is the underlying window row\'s id — virtual occurrences of a recurring template (computed on the fly when the worker has not materialized them yet) all carry the template\'s id. ``occurrence_start`` is the key events are deduped and sorted by; ``starts_at``/``ends_at`` are the occurrence\'s actual bounds.

## Properties

Name | Type
------------ | -------------
`ends_at` | Date
`id` | number
`is_recurring` | boolean
`monitor_id` | number
`monitor_name` | string
`occurrence_start` | Date
`starts_at` | Date
`status` | string
`title` | string

## Example

```typescript
import type { MaintenanceCalendarEvent } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "ends_at": null,
  "id": null,
  "is_recurring": null,
  "monitor_id": null,
  "monitor_name": null,
  "occurrence_start": null,
  "starts_at": null,
  "status": null,
  "title": null,
} satisfies MaintenanceCalendarEvent

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as MaintenanceCalendarEvent
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


