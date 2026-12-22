
# ConfigSloImport

One SLO in an import payload — ``monitor`` names the monitor to attach to.  Same bounds as SloTargetCreateRequest; the monitor is resolved by name within the org (payload monitors first, then existing rows).

## Properties

Name | Type
------------ | -------------
`burn_rate_threshold` | number
`monitor` | string
`name` | string
`target_pct` | number
`window_days` | number

## Example

```typescript
import type { ConfigSloImport } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "burn_rate_threshold": null,
  "monitor": null,
  "name": null,
  "target_pct": null,
  "window_days": null,
} satisfies ConfigSloImport

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as ConfigSloImport
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


