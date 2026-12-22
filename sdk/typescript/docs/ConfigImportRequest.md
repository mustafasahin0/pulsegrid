
# ConfigImportRequest

POST /config/import body.  ``dry_run`` defaults to true — the safe default: a payload is only previewed unless the caller explicitly asks for the apply. Monitors upsert by name within the org; SLOs upsert by (monitor name, SLO name). Org-local references (groups, escalation policies) are not part of the payload and are never touched.

## Properties

Name | Type
------------ | -------------
`dry_run` | boolean
`monitors` | [Array&lt;ConfigMonitorImport&gt;](ConfigMonitorImport.md)
`name` | string
`slos` | [Array&lt;ConfigSloImport&gt;](ConfigSloImport.md)

## Example

```typescript
import type { ConfigImportRequest } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "dry_run": null,
  "monitors": null,
  "name": null,
  "slos": null,
} satisfies ConfigImportRequest

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as ConfigImportRequest
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


