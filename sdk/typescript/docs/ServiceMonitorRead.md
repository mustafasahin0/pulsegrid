
# ServiceMonitorRead

A monitor linked to a service, with its live check signal.

## Properties

Name | Type
------------ | -------------
`id` | number
`is_active` | boolean
`last_checked_at` | Date
`last_status` | string
`name` | string
`url` | string

## Example

```typescript
import type { ServiceMonitorRead } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "id": null,
  "is_active": null,
  "last_checked_at": null,
  "last_status": null,
  "name": null,
  "url": null,
} satisfies ServiceMonitorRead

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as ServiceMonitorRead
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


