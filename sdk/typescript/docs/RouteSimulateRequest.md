
# RouteSimulateRequest

A candidate alert payload to match against the org\'s active rules.  ``severity`` is optional (a rule with a ``match_severity`` filter only matches when it equals this), and ``tags`` defaults to an empty list. Neither is required — an empty payload matches exactly the rules whose filters are all unset.

## Properties

Name | Type
------------ | -------------
`severity` | string
`tags` | Array&lt;string&gt;

## Example

```typescript
import type { RouteSimulateRequest } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "severity": null,
  "tags": null,
} satisfies RouteSimulateRequest

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as RouteSimulateRequest
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


