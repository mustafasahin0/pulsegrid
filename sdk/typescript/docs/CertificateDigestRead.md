
# CertificateDigestRead


## Properties

Name | Type
------------ | -------------
`expired` | number
`expiring` | [Array&lt;CertificateDigestItem&gt;](CertificateDigestItem.md)
`expiring_soon` | number
`never_checked` | number
`total` | number
`untracked_https_hosts` | [Array&lt;UntrackedHttpsHost&gt;](UntrackedHttpsHost.md)
`valid` | number

## Example

```typescript
import type { CertificateDigestRead } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "expired": null,
  "expiring": null,
  "expiring_soon": null,
  "never_checked": null,
  "total": null,
  "untracked_https_hosts": null,
  "valid": null,
} satisfies CertificateDigestRead

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as CertificateDigestRead
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


