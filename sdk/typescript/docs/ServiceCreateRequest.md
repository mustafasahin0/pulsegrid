
# ServiceCreateRequest


## Properties

Name | Type
------------ | -------------
`description` | string
`name` | string
`owner_email` | string
`repo_url` | string
`slug` | string
`tier` | string

## Example

```typescript
import type { ServiceCreateRequest } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "description": null,
  "name": null,
  "owner_email": null,
  "repo_url": null,
  "slug": null,
  "tier": null,
} satisfies ServiceCreateRequest

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as ServiceCreateRequest
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


