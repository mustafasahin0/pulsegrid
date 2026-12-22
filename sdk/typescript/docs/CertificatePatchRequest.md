
# CertificatePatchRequest

Partial update — only the provided fields change.  All patchable columns are NOT NULL (the snapshot/status columns are owned by ``record-check``), so an explicit ``null`` is rejected.

## Properties

Name | Type
------------ | -------------
`hostname` | string
`port` | number
`warn_days_before` | number

## Example

```typescript
import type { CertificatePatchRequest } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "hostname": null,
  "port": null,
  "warn_days_before": null,
} satisfies CertificatePatchRequest

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as CertificatePatchRequest
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


