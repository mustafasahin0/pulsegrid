
# RoutingRuleRead

A rule as returned by the API.  ``target_config`` comes from the model\'s parsing property, so invalid stored JSON degrades to ``{}`` instead of breaking a listing.

## Properties

Name | Type
------------ | -------------
`created_at` | Date
`id` | number
`is_active` | boolean
`match_severity` | string
`match_tag` | string
`name` | string
`org_id` | number
`priority` | number
`target_channel` | string
`target_config` | { [key: string]: any; }

## Example

```typescript
import type { RoutingRuleRead } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "created_at": null,
  "id": null,
  "is_active": null,
  "match_severity": null,
  "match_tag": null,
  "name": null,
  "org_id": null,
  "priority": null,
  "target_channel": null,
  "target_config": null,
} satisfies RoutingRuleRead

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as RoutingRuleRead
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


