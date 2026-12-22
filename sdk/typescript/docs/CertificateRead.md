
# CertificateRead


## Properties

Name | Type
------------ | -------------
`created_at` | Date
`expires_at` | Date
`hostname` | string
`id` | number
`issuer` | string
`last_checked_at` | Date
`org_id` | number
`port` | number
`status` | string
`subject` | string
`warn_days_before` | number

## Example

```typescript
import type { CertificateRead } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "created_at": null,
  "expires_at": null,
  "hostname": null,
  "id": null,
  "issuer": null,
  "last_checked_at": null,
  "org_id": null,
  "port": null,
  "status": null,
  "subject": null,
  "warn_days_before": null,
} satisfies CertificateRead

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as CertificateRead
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


