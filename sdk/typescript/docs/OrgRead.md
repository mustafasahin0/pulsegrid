
# OrgRead


## Properties

Name | Type
------------ | -------------
`announcement_banner` | string
`brand_color` | string
`created_at` | Date
`id` | number
`logo_url` | string
`max_monitors` | number
`name` | string
`plan` | string
`slug` | string

## Example

```typescript
import type { OrgRead } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "announcement_banner": null,
  "brand_color": null,
  "created_at": null,
  "id": null,
  "logo_url": null,
  "max_monitors": null,
  "name": null,
  "plan": null,
  "slug": null,
} satisfies OrgRead

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as OrgRead
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


