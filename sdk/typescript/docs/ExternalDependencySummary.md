
# ExternalDependencySummary

Org-wide counts by current status.

## Properties

Name | Type
------------ | -------------
`degraded` | number
`maintenance` | number
`operational` | number
`outage` | number
`total` | number

## Example

```typescript
import type { ExternalDependencySummary } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "degraded": null,
  "maintenance": null,
  "operational": null,
  "outage": null,
  "total": null,
} satisfies ExternalDependencySummary

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as ExternalDependencySummary
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


