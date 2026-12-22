
# CustomDashboardPatchRequest

Partial update — only the fields present in the payload change.

## Properties

Name | Type
------------ | -------------
`description` | string
`is_public` | boolean
`name` | string
`widgets` | [Array&lt;DashboardWidget&gt;](DashboardWidget.md)

## Example

```typescript
import type { CustomDashboardPatchRequest } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "description": null,
  "is_public": null,
  "name": null,
  "widgets": null,
} satisfies CustomDashboardPatchRequest

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as CustomDashboardPatchRequest
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


