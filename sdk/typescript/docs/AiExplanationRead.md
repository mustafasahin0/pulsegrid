
# AiExplanationRead


## Properties

Name | Type
------------ | -------------
`evidence` | any
`explanation` | string
`fallback` | boolean
`kind` | string
`risk` | string
`title` | string

## Example

```typescript
import type { AiExplanationRead } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "evidence": null,
  "explanation": null,
  "fallback": null,
  "kind": null,
  "risk": null,
  "title": null,
} satisfies AiExplanationRead

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as AiExplanationRead
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


