
# RoutingRulePatchRequest

Partial update — only the provided fields change.  The NOT NULL columns reject an explicit ``null``; the two match filters are nullable, so an explicit ``null`` there *clears* the filter (the rule then matches any severity / any tag set).

## Properties

Name | Type
------------ | -------------
`is_active` | boolean
`match_severity` | string
`match_tag` | string
`name` | string
`priority` | number
`target_channel` | string
`target_config` | { [key: string]: any; }

## Example

```typescript
import type { RoutingRulePatchRequest } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "is_active": null,
  "match_severity": null,
  "match_tag": null,
  "name": null,
  "priority": null,
  "target_channel": null,
  "target_config": null,
} satisfies RoutingRulePatchRequest

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as RoutingRulePatchRequest
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


