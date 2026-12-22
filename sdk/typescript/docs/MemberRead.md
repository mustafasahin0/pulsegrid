
# MemberRead


## Properties

Name | Type
------------ | -------------
`email` | string
`full_name` | string
`id` | number
`joined_at` | Date
`role` | string

## Example

```typescript
import type { MemberRead } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "email": null,
  "full_name": null,
  "id": null,
  "joined_at": null,
  "role": null,
} satisfies MemberRead

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as MemberRead
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


