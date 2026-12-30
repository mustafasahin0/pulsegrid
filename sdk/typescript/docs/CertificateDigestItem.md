
# CertificateDigestItem

One expiring/expired certificate in the digest, with a Rust-side `days_until_expiry` (floor division on seconds).

## Properties

Name | Type
------------ | -------------
`days_until_expiry` | number
`expires_at` | Date
`hostname` | string
`id` | number
`last_checked_at` | Date
`port` | number
`status` | string
`warn_days_before` | number

## Example

```typescript
import type { CertificateDigestItem } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "days_until_expiry": null,
  "expires_at": null,
  "hostname": null,
  "id": null,
  "last_checked_at": null,
  "port": null,
  "status": null,
  "warn_days_before": null,
} satisfies CertificateDigestItem

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as CertificateDigestItem
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


