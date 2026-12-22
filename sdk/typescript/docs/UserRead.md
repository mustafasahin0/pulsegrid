
# UserRead


## Properties

Name | Type
------------ | -------------
`email` | string
`full_name` | string
`id` | number

## Example

```typescript
import type { UserRead } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "email": null,
  "full_name": null,
  "id": null,
} satisfies UserRead

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as UserRead
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


