
# EscalationPolicyUpdateRequest

Partial update — only the provided fields change.  ``name`` is a NOT NULL column and ``steps`` is a required wholesale-replace collection (``min_length=1`` at creation), so an explicit ``null`` on either is a client error and is rejected here (issue #156: the null used to fall through the handler\'s ``is not None`` guards to a misleading 200 no-op). ``description`` maps to a nullable column and an explicit ``null`` remains the documented \"clear this\" path — it is deliberately NOT in the guard list, and a blanket reject-all-nulls here would be a silent regression.

## Properties

Name | Type
------------ | -------------
`description` | string
`name` | string
`steps` | [Array&lt;EscalationStepCreate&gt;](EscalationStepCreate.md)

## Example

```typescript
import type { EscalationPolicyUpdateRequest } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "description": null,
  "name": null,
  "steps": null,
} satisfies EscalationPolicyUpdateRequest

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as EscalationPolicyUpdateRequest
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


