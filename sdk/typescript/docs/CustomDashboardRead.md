
# CustomDashboardRead

Dashboard as returned by the API (``widgets`` reads the model property).

## Properties

Name | Type
------------ | -------------
`created_at` | Date
`created_by_id` | number
`description` | string
`id` | number
`is_public` | boolean
`name` | string
`org_id` | number
`share_token` | string
`updated_at` | Date
`widgets` | [Array&lt;DashboardWidget&gt;](DashboardWidget.md)

## Example

```typescript
import type { CustomDashboardRead } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "created_at": null,
  "created_by_id": null,
  "description": null,
  "id": null,
  "is_public": null,
  "name": null,
  "org_id": null,
  "share_token": null,
  "updated_at": null,
  "widgets": null,
} satisfies CustomDashboardRead

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as CustomDashboardRead
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


