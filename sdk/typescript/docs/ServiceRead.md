
# ServiceRead

Service as returned by the API.

## Properties

Name | Type
------------ | -------------
`created_at` | Date
`description` | string
`id` | number
`name` | string
`org_id` | number
`owner_email` | string
`repo_url` | string
`slug` | string
`tier` | string

## Example

```typescript
import type { ServiceRead } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "created_at": null,
  "description": null,
  "id": null,
  "name": null,
  "org_id": null,
  "owner_email": null,
  "repo_url": null,
  "slug": null,
  "tier": null,
} satisfies ServiceRead

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as ServiceRead
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


