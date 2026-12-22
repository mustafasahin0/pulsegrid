
# OnCallCalendarTokenRead

Mint-or-return result for a schedule\'s public .ics feed (V15.4).

## Properties

Name | Type
------------ | -------------
`feed_path` | string
`schedule_id` | number
`token` | string

## Example

```typescript
import type { OnCallCalendarTokenRead } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "feed_path": null,
  "schedule_id": null,
  "token": null,
} satisfies OnCallCalendarTokenRead

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as OnCallCalendarTokenRead
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


