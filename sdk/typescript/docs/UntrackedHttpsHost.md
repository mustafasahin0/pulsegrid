
# UntrackedHttpsHost

An https monitor host with no `tracked_certificates` row — a discovery hint for the copilot, never auto-inserted.

## Properties

Name | Type
------------ | -------------
`hostname` | string
`monitor_count` | number
`port` | number

## Example

```typescript
import type { UntrackedHttpsHost } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "hostname": null,
  "monitor_count": null,
  "port": null,
} satisfies UntrackedHttpsHost

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as UntrackedHttpsHost
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


