
# WorkflowStep

One HTTP request inside a synthetic workflow.  Later steps can reference values extracted by earlier ones through ``{{var}}`` placeholders in ``url``, ``headers``, and ``body``. ``extract_var`` / ``extract_path`` pull a JSON value out of this step\'s response (dotted path, e.g. ``data.token`` or ``items.0.id``); ``assert_contains`` requires a substring in the response body.

## Properties

Name | Type
------------ | -------------
`assert_contains` | string
`body` | string
`expected_status` | number
`extract_path` | string
`extract_var` | string
`headers` | { [key: string]: string; }
`method` | string
`name` | string
`url` | string

## Example

```typescript
import type { WorkflowStep } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "assert_contains": null,
  "body": null,
  "expected_status": null,
  "extract_path": null,
  "extract_var": null,
  "headers": null,
  "method": null,
  "name": null,
  "url": null,
} satisfies WorkflowStep

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as WorkflowStep
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


