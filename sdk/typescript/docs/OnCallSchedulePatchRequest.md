
# OnCallSchedulePatchRequest

Partial update — omitted fields are untouched. No field may be set to an explicit ``null`` (#133): ``name``, ``timezone``, ``rotation_type`` and ``handoff_hour_utc`` are NOT NULL columns, and ``participants`` — although its ``participants_json`` column *is* nullable — is assigned through a property setter that does ``json.dumps(list(value))``, so a null raises ``TypeError`` before the handler ever commits. A roster is replaced wholesale or not at all; there is no \"clear the roster\" meaning here (an empty roster is rejected at create time by ``min_length=1``).

## Properties

Name | Type
------------ | -------------
`handoff_hour_utc` | number
`name` | string
`participants` | [Array&lt;OnCallParticipant&gt;](OnCallParticipant.md)
`rotation_type` | string
`timezone` | string

## Example

```typescript
import type { OnCallSchedulePatchRequest } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "handoff_hour_utc": null,
  "name": null,
  "participants": null,
  "rotation_type": null,
  "timezone": null,
} satisfies OnCallSchedulePatchRequest

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as OnCallSchedulePatchRequest
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


