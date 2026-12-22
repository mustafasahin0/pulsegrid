
# StatusIncidentUpdate


## Properties

Name | Type
------------ | -------------
`created_at` | Date
`id` | number
`message` | string
`status` | string

## Example

```typescript
import type { StatusIncidentUpdate } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "created_at": null,
  "id": null,
  "message": null,
  "status": null,
} satisfies StatusIncidentUpdate

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as StatusIncidentUpdate
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


