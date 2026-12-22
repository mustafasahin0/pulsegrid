
# CertificateCheckRequest

Observed snapshot for ``record-check`` — every field optional.  A bare ``{}`` just stamps ``last_checked_at`` and recomputes ``status`` from the stored ``expires_at``; provided fields overwrite the stored snapshot (an explicit ``null`` clears that column).

## Properties

Name | Type
------------ | -------------
`expires_at` | Date
`issuer` | string
`subject` | string

## Example

```typescript
import type { CertificateCheckRequest } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "expires_at": null,
  "issuer": null,
  "subject": null,
} satisfies CertificateCheckRequest

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as CertificateCheckRequest
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


