
# MaintenanceOccurrencePreview

One computed occurrence from :func:`GET /maintenance-windows/{id}/occurrences`.

## Properties

Name | Type
------------ | -------------
`ends_at` | Date
`starts_at` | Date

## Example

```typescript
import type { MaintenanceOccurrencePreview } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "ends_at": null,
  "starts_at": null,
} satisfies MaintenanceOccurrencePreview

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as MaintenanceOccurrencePreview
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


