
# WidgetData

One computed widget: its resolved title plus live aggregated data.

## Properties

Name | Type
------------ | -------------
`data` | { [key: string]: any; }
`title` | string
`type` | string

## Example

```typescript
import type { WidgetData } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "data": null,
  "title": null,
  "type": null,
} satisfies WidgetData

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as WidgetData
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


