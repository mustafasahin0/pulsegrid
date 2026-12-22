
# ProbeAgentJobRead

One due monitor handed to a probe agent (V16.2 polling).  Carries everything the agent needs to execute the check itself. Agents are trusted org runners, so custom request headers travel with the job (their values must still never be logged). Agent- assigned monitors ignore ``regions_json``: the agent executes each job exactly once.

## Properties

Name | Type
------------ | -------------
`degraded_threshold_ms` | number
`expected_status` | number
`interval_seconds` | number
`json_path_assertion` | string
`keyword` | string
`method` | string
`monitor_id` | number
`monitor_type` | string
`name` | string
`request_body` | string
`request_headers_json` | string
`timeout_ms` | number
`url` | string

## Example

```typescript
import type { ProbeAgentJobRead } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "degraded_threshold_ms": null,
  "expected_status": null,
  "interval_seconds": null,
  "json_path_assertion": null,
  "keyword": null,
  "method": null,
  "monitor_id": null,
  "monitor_type": null,
  "name": null,
  "request_body": null,
  "request_headers_json": null,
  "timeout_ms": null,
  "url": null,
} satisfies ProbeAgentJobRead

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as ProbeAgentJobRead
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


