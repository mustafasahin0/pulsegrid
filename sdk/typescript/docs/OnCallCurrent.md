
# OnCallCurrent

Who is on call right now for one schedule.  ``source`` says where the responder came from: an active override (``starts_at <= now < ends_at``, latest wins) takes precedence over the computed rotation slot. ``next_handoff_at`` is the override\'s end while an override is active, otherwise the next rotation boundary — and None when the schedule has no usable participants.

## Properties

Name | Type
------------ | -------------
`active_override` | [OnCallOverrideRead](OnCallOverrideRead.md)
`next_handoff_at` | Date
`responder` | [OnCallResponder](OnCallResponder.md)
`schedule_id` | number
`source` | string

## Example

```typescript
import type { OnCallCurrent } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "active_override": null,
  "next_handoff_at": null,
  "responder": null,
  "schedule_id": null,
  "source": null,
} satisfies OnCallCurrent

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as OnCallCurrent
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


