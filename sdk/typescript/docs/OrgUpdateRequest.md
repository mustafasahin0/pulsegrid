
# OrgUpdateRequest


## Properties

Name | Type
------------ | -------------
`announcement_banner` | string
`brand_color` | string
`logo_url` | string
`name` | string

## Example

```typescript
import type { OrgUpdateRequest } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "announcement_banner": null,
  "brand_color": null,
  "logo_url": null,
  "name": null,
} satisfies OrgUpdateRequest

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as OrgUpdateRequest
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


