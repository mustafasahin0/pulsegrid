
# MonitorDependencyList

``GET /monitors/{id}/dependencies`` — both directions.  ``depends_on``: monitors this one depends on (upstream). ``used_by``: monitors that depend on this one (downstream).

## Properties

Name | Type
------------ | -------------
`depends_on` | [Array&lt;MonitorDependencyRead&gt;](MonitorDependencyRead.md)
`used_by` | [Array&lt;MonitorDependencyRead&gt;](MonitorDependencyRead.md)

## Example

```typescript
import type { MonitorDependencyList } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "depends_on": null,
  "used_by": null,
} satisfies MonitorDependencyList

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as MonitorDependencyList
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


