
# CertificateCreateRequest

Register a hostname to track.  Only the tracking parameters live here — the observed certificate snapshot (``issuer`` / ``subject`` / ``expires_at``) and the derived ``status`` are written exclusively by ``record-check``.

## Properties

Name | Type
------------ | -------------
`hostname` | string
`port` | number
`warn_days_before` | number

## Example

```typescript
import type { CertificateCreateRequest } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "hostname": null,
  "port": null,
  "warn_days_before": null,
} satisfies CertificateCreateRequest

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as CertificateCreateRequest
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


