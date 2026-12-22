
# AcceptInviteRequest

Accept an org invite.  Two modes: new users post ``password`` (plus optional ``name``) to create their account and join in one step; existing users call the endpoint with a Bearer token instead (their email must match the invite).

## Properties

Name | Type
------------ | -------------
`name` | string
`password` | string
`token` | string

## Example

```typescript
import type { AcceptInviteRequest } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "name": null,
  "password": null,
  "token": null,
} satisfies AcceptInviteRequest

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as AcceptInviteRequest
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


