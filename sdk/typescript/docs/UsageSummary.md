
# UsageSummary


## Properties

Name | Type
------------ | -------------
`plan_tier` | string
`resources` | [Array&lt;UsageResource&gt;](UsageResource.md)
`updated_at` | Date

## Example

```typescript
import type { UsageSummary } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "plan_tier": null,
  "resources": null,
  "updated_at": null,
} satisfies UsageSummary

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as UsageSummary
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


