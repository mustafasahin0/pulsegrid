
# MonitorGroupRead


## Properties

Name | Type
------------ | -------------
`color` | string
`created_at` | Date
`description` | string
`id` | number
`name` | string
`org_id` | number
`slug` | string

## Example

```typescript
import type { MonitorGroupRead } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "color": null,
  "created_at": null,
  "description": null,
  "id": null,
  "name": null,
  "org_id": null,
  "slug": null,
} satisfies MonitorGroupRead

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as MonitorGroupRead
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


