
# AlertChannelRead


## Properties

Name | Type
------------ | -------------
`active_hours` | Array&lt;{ [key: string]: any; }&gt;
`config` | { [key: string]: any; }
`created_at` | Date
`id` | number
`is_active` | boolean
`org_id` | number
`type` | string

## Example

```typescript
import type { AlertChannelRead } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "active_hours": null,
  "config": null,
  "created_at": null,
  "id": null,
  "is_active": null,
  "org_id": null,
  "type": null,
} satisfies AlertChannelRead

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as AlertChannelRead
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


