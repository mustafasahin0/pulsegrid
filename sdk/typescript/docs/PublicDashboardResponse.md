
# PublicDashboardResponse

Read-only public view — never carries the share token or org id.

## Properties

Name | Type
------------ | -------------
`description` | string
`generated_at` | Date
`id` | number
`name` | string
`org_name` | string
`widgets` | [Array&lt;WidgetData&gt;](WidgetData.md)

## Example

```typescript
import type { PublicDashboardResponse } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "description": null,
  "generated_at": null,
  "id": null,
  "name": null,
  "org_name": null,
  "widgets": null,
} satisfies PublicDashboardResponse

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as PublicDashboardResponse
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


