
# FillStep


## Properties

Name | Type
------------ | -------------
`action` | string
`name` | string
`selector` | string
`timeout_ms` | number
`value` | string

## Example

```typescript
import type { FillStep } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "action": null,
  "name": null,
  "selector": null,
  "timeout_ms": null,
  "value": null,
} satisfies FillStep

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as FillStep
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


