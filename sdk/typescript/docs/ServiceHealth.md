
# ServiceHealth

Health computed from a service\'s *active* linked monitors.  ``down`` wins over ``degraded`` wins over ``up``; a service with no linked monitors (or none ever checked) reads as ``unknown``.

## Properties

Name | Type
------------ | -------------
`monitors` | [Array&lt;ServiceMonitorRead&gt;](ServiceMonitorRead.md)
`status` | string

## Example

```typescript
import type { ServiceHealth } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "monitors": null,
  "status": null,
} satisfies ServiceHealth

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as ServiceHealth
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


