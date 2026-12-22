
# AuditLogRead


## Properties

Name | Type
------------ | -------------
`action` | string
`actor_user_id` | number
`created_at` | Date
`id` | number
`ip_address` | string
`metadata` | { [key: string]: any; }
`org_id` | number
`resource_id` | string
`resource_type` | string

## Example

```typescript
import type { AuditLogRead } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "action": null,
  "actor_user_id": null,
  "created_at": null,
  "id": null,
  "ip_address": null,
  "metadata": null,
  "org_id": null,
  "resource_id": null,
  "resource_type": null,
} satisfies AuditLogRead

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as AuditLogRead
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


