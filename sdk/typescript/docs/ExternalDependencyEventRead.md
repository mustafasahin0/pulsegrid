
# ExternalDependencyEventRead


## Properties

Name | Type
------------ | -------------
`dependency_id` | number
`id` | number
`new_status` | string
`note` | string
`previous_status` | string
`recorded_at` | Date

## Example

```typescript
import type { ExternalDependencyEventRead } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "dependency_id": null,
  "id": null,
  "new_status": null,
  "note": null,
  "previous_status": null,
  "recorded_at": null,
} satisfies ExternalDependencyEventRead

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as ExternalDependencyEventRead
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


