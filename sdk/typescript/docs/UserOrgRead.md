
# UserOrgRead

One of the caller\'s org memberships (issue #80 org switcher).  Returned by ``GET /auth/orgs``; the ``organization.slug`` is what the ``X-Org-Slug`` header (and the WS ``?org=`` parameter) select on.

## Properties

Name | Type
------------ | -------------
`organization` | [OrgRead](OrgRead.md)
`role` | string

## Example

```typescript
import type { UserOrgRead } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "organization": null,
  "role": null,
} satisfies UserOrgRead

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as UserOrgRead
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


