
# AlertFatigueUserStats

One team member\'s page load inside the analysis window.

## Properties

Name | Type
------------ | -------------
`email` | string
`full_name` | string
`off_hours_pages` | number
`pages_received` | number
`user_id` | number

## Example

```typescript
import type { AlertFatigueUserStats } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "email": null,
  "full_name": null,
  "off_hours_pages": null,
  "pages_received": null,
  "user_id": null,
} satisfies AlertFatigueUserStats

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as AlertFatigueUserStats
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


