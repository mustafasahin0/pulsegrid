
# ExternalDependencyRead


## Properties

Name | Type
------------ | -------------
`created_at` | Date
`current_status` | string
`id` | number
`last_checked_at` | Date
`last_note` | string
`name` | string
`org_id` | number
`provider` | string
`status_url` | string

## Example

```typescript
import type { ExternalDependencyRead } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "created_at": null,
  "current_status": null,
  "id": null,
  "last_checked_at": null,
  "last_note": null,
  "name": null,
  "org_id": null,
  "provider": null,
  "status_url": null,
} satisfies ExternalDependencyRead

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as ExternalDependencyRead
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


