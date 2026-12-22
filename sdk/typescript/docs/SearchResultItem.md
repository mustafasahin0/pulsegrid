
# SearchResultItem

One hit in the grouped search response.  ``subtitle`` / ``status`` / ``severity`` are type-specific display hints (monitor URL, incident status/severity, deployment status, service tier, ...) and ``timestamp`` is the row\'s display time (created / started / deployed) — any of them may be null.

## Properties

Name | Type
------------ | -------------
`id` | number
`severity` | string
`status` | string
`subtitle` | string
`timestamp` | Date
`title` | string

## Example

```typescript
import type { SearchResultItem } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "id": null,
  "severity": null,
  "status": null,
  "subtitle": null,
  "timestamp": null,
  "title": null,
} satisfies SearchResultItem

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as SearchResultItem
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


