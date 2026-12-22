
# StatusArchiveMonth

One calendar month of the incident archive (incidents newest first).

## Properties

Name | Type
------------ | -------------
`incidents` | [Array&lt;StatusArchiveIncident&gt;](StatusArchiveIncident.md)
`month` | string

## Example

```typescript
import type { StatusArchiveMonth } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "incidents": null,
  "month": null,
} satisfies StatusArchiveMonth

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as StatusArchiveMonth
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


