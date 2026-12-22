
# DeploymentRead


## Properties

Name | Type
------------ | -------------
`commit_sha` | string
`deployed_at` | Date
`deployed_by` | string
`environment` | string
`id` | number
`org_id` | number
`service_id` | number
`status` | string
`summary` | string
`version` | string

## Example

```typescript
import type { DeploymentRead } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "commit_sha": null,
  "deployed_at": null,
  "deployed_by": null,
  "environment": null,
  "id": null,
  "org_id": null,
  "service_id": null,
  "status": null,
  "summary": null,
  "version": null,
} satisfies DeploymentRead

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as DeploymentRead
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


