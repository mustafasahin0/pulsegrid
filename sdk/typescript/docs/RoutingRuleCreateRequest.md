
# RoutingRuleCreateRequest

Register a routing rule.  ``target_config`` is the channel-specific config object (``{\"emails\": [...]}`` for email, ``{\"webhook_url\": ...}`` for a hook). The two match filters narrow the rule: a filter left NULL matches anything, so a rule with neither set is the catch-all.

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
import type { RoutingRuleCreateRequest } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "is_active": null,
  "match_severity": null,
  "match_tag": null,
  "name": null,
  "priority": null,
  "target_channel": null,
  "target_config": null,
} satisfies RoutingRuleCreateRequest

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as RoutingRuleCreateRequest
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


