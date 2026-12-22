
# CheckoutRequest

Start a Stripe Checkout Session for a paid plan.  ``plan_id`` is validated in the handler (not by a Literal) so that ``free`` and unknown plans answer 400, per the billing API contract.

## Properties

Name | Type
------------ | -------------
`plan_id` | string

## Example

```typescript
import type { CheckoutRequest } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "plan_id": null,
} satisfies CheckoutRequest

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as CheckoutRequest
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


