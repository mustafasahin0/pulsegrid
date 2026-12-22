
# DeliveryHealthReport

Delivery health over a trailing window (V14.4).  Counting rule (precise): for webhook and notification deliveries, attempts are grouped by ``group_id`` (a null group is a singleton group per row). A logical delivery is counted in the window when it has at least one attempt row inside the window, and its outcome is its *latest attempt inside the window* (max attempt number, then id): ``delivered`` → delivered, ``failed``/``dead`` → failed, ``retry_scheduled`` → in-flight (counted in ``attempts`` only). Subscriber-webhook rows have no groups and count directly (``sent`` → delivered, ``failed`` → failed, ``queued``/ ``retry_scheduled`` → in-flight). ``attempts`` therefore counts logical deliveries, not raw attempt rows. Org totals aggregate every logical delivery in the org (including notification groups whose channel was since deleted — those appear in totals but in no per-target row); per-target rows additionally include targets with zero activity in the window (success rate null).

## Properties

Name | Type
------------ | -------------
`days` | number
`targets` | [Array&lt;DeliveryHealthTarget&gt;](DeliveryHealthTarget.md)
`totals` | [DeliveryHealthTotals](DeliveryHealthTotals.md)
`window_start` | Date

## Example

```typescript
import type { DeliveryHealthReport } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "days": null,
  "targets": null,
  "totals": null,
  "window_start": null,
} satisfies DeliveryHealthReport

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as DeliveryHealthReport
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


