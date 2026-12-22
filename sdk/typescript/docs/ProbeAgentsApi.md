# ProbeAgentsApi

All URIs are relative to *http://localhost*

| Method | HTTP request | Description |
|------------- | ------------- | -------------|
| [**createProbeAgentApiV1ProbeAgentsPost**](ProbeAgentsApi.md#createprobeagentapiv1probeagentspost) | **POST** /api/v1/probe-agents | Create Probe Agent |
| [**deleteProbeAgentApiV1ProbeAgentsAgentIdDelete**](ProbeAgentsApi.md#deleteprobeagentapiv1probeagentsagentiddelete) | **DELETE** /api/v1/probe-agents/{agent_id} | Delete Probe Agent |
| [**enrollProbeAgentApiV1ProbeAgentsEnrollPost**](ProbeAgentsApi.md#enrollprobeagentapiv1probeagentsenrollpost) | **POST** /api/v1/probe-agents/enroll | Enroll Probe Agent |
| [**listProbeAgentJobsApiV1ProbeAgentsMeJobsGet**](ProbeAgentsApi.md#listprobeagentjobsapiv1probeagentsmejobsget) | **GET** /api/v1/probe-agents/me/jobs | List Probe Agent Jobs |
| [**listProbeAgentsApiV1ProbeAgentsGet**](ProbeAgentsApi.md#listprobeagentsapiv1probeagentsget) | **GET** /api/v1/probe-agents | List Probe Agents |
| [**postProbeAgentResultApiV1ProbeAgentsMeResultsPost**](ProbeAgentsApi.md#postprobeagentresultapiv1probeagentsmeresultspost) | **POST** /api/v1/probe-agents/me/results | Post Probe Agent Result |
| [**probeAgentHeartbeatApiV1ProbeAgentsMeHeartbeatPost**](ProbeAgentsApi.md#probeagentheartbeatapiv1probeagentsmeheartbeatpost) | **POST** /api/v1/probe-agents/me/heartbeat | Probe Agent Heartbeat |
| [**rotateProbeAgentSigningKeyApiV1ProbeAgentsAgentIdRotateSigningKeyPost**](ProbeAgentsApi.md#rotateprobeagentsigningkeyapiv1probeagentsagentidrotatesigningkeypost) | **POST** /api/v1/probe-agents/{agent_id}/rotate-signing-key | Rotate Probe Agent Signing Key |
| [**updateProbeAgentApiV1ProbeAgentsAgentIdPatch**](ProbeAgentsApi.md#updateprobeagentapiv1probeagentsagentidpatch) | **PATCH** /api/v1/probe-agents/{agent_id} | Update Probe Agent |



## createProbeAgentApiV1ProbeAgentsPost

> ResponseCreateProbeAgentApiV1ProbeAgentsPost createProbeAgentApiV1ProbeAgentsPost(probeAgentCreateRequest)

Create Probe Agent

### Example

```ts
import {
  Configuration,
  ProbeAgentsApi,
} from '@pulsegrid/sdk';
import type { CreateProbeAgentApiV1ProbeAgentsPostRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new ProbeAgentsApi(config);

  const body = {
    // ProbeAgentCreateRequest
    probeAgentCreateRequest: ...,
  } satisfies CreateProbeAgentApiV1ProbeAgentsPostRequest;

  try {
    const data = await api.createProbeAgentApiV1ProbeAgentsPost(body);
    console.log(data);
  } catch (error) {
    console.error(error);
  }
}

// Run the test
example().catch(console.error);
```

### Parameters


| Name | Type | Description  | Notes |
|------------- | ------------- | ------------- | -------------|
| **probeAgentCreateRequest** | [ProbeAgentCreateRequest](ProbeAgentCreateRequest.md) |  | |

### Return type

[**ResponseCreateProbeAgentApiV1ProbeAgentsPost**](ResponseCreateProbeAgentApiV1ProbeAgentsPost.md)

### Authorization

[APIKeyHeader](../README.md#APIKeyHeader), [OAuth2PasswordBearer password](../README.md#OAuth2PasswordBearer-password)

### HTTP request headers

- **Content-Type**: `application/json`
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **201** | Successful Response |  -  |
| **422** | Validation Error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## deleteProbeAgentApiV1ProbeAgentsAgentIdDelete

> deleteProbeAgentApiV1ProbeAgentsAgentIdDelete(agentId)

Delete Probe Agent

### Example

```ts
import {
  Configuration,
  ProbeAgentsApi,
} from '@pulsegrid/sdk';
import type { DeleteProbeAgentApiV1ProbeAgentsAgentIdDeleteRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new ProbeAgentsApi(config);

  const body = {
    // number
    agentId: 56,
  } satisfies DeleteProbeAgentApiV1ProbeAgentsAgentIdDeleteRequest;

  try {
    const data = await api.deleteProbeAgentApiV1ProbeAgentsAgentIdDelete(body);
    console.log(data);
  } catch (error) {
    console.error(error);
  }
}

// Run the test
example().catch(console.error);
```

### Parameters


| Name | Type | Description  | Notes |
|------------- | ------------- | ------------- | -------------|
| **agentId** | `number` |  | [Defaults to `undefined`] |

### Return type

`void` (Empty response body)

### Authorization

[APIKeyHeader](../README.md#APIKeyHeader), [OAuth2PasswordBearer password](../README.md#OAuth2PasswordBearer-password)

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **204** | Successful Response |  -  |
| **422** | Validation Error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## enrollProbeAgentApiV1ProbeAgentsEnrollPost

> ProbeAgentEnrolled enrollProbeAgentApiV1ProbeAgentsEnrollPost(probeAgentEnrollRequest)

Enroll Probe Agent

One-time enrollment exchange: enrollment token -&gt; signing secret.  Unauthenticated by design — the enrollment token is the credential. The token is consumed atomically (rowcount must be 1), so a replay or a concurrent duplicate enroll can never mint a second secret. Unknown hash -&gt; 401; id mismatch -&gt; 404; used or expired -&gt; 410. The signing secret is returned exactly once and never again.

### Example

```ts
import {
  Configuration,
  ProbeAgentsApi,
} from '@pulsegrid/sdk';
import type { EnrollProbeAgentApiV1ProbeAgentsEnrollPostRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const api = new ProbeAgentsApi();

  const body = {
    // ProbeAgentEnrollRequest
    probeAgentEnrollRequest: ...,
  } satisfies EnrollProbeAgentApiV1ProbeAgentsEnrollPostRequest;

  try {
    const data = await api.enrollProbeAgentApiV1ProbeAgentsEnrollPost(body);
    console.log(data);
  } catch (error) {
    console.error(error);
  }
}

// Run the test
example().catch(console.error);
```

### Parameters


| Name | Type | Description  | Notes |
|------------- | ------------- | ------------- | -------------|
| **probeAgentEnrollRequest** | [ProbeAgentEnrollRequest](ProbeAgentEnrollRequest.md) |  | |

### Return type

[**ProbeAgentEnrolled**](ProbeAgentEnrolled.md)

### Authorization

No authorization required

### HTTP request headers

- **Content-Type**: `application/json`
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **201** | Successful Response |  -  |
| **422** | Validation Error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## listProbeAgentJobsApiV1ProbeAgentsMeJobsGet

> Array&lt;ProbeAgentJobRead&gt; listProbeAgentJobsApiV1ProbeAgentsMeJobsGet(limit)

List Probe Agent Jobs

Agent-auth job polling (V16.2): due monitors assigned to this agent.  Due &#x3D; assigned to this agent in its org, not paused, and either never checked or last checked at least &#x60;&#x60;interval_seconds&#x60;&#x60; ago (the shared &#x60;&#x60;monitor_is_due&#x60;&#x60; predicate the cloud worker uses). Ordered oldest first (never-checked first, then ascending &#x60;&#x60;last_checked_at&#x60;&#x60;, id breaks ties) and bounded by &#x60;&#x60;limit&#x60;&#x60;. Polling is read-only for monitors: it never mutates &#x60;&#x60;last_checked_at&#x60;&#x60; — only a posted result (V16.3) advances it.  Agents are trusted org runners: job payloads carry the monitor\&#39;s custom request headers so agents can execute authenticated checks (header values must still never be logged).

### Example

```ts
import {
  Configuration,
  ProbeAgentsApi,
} from '@pulsegrid/sdk';
import type { ListProbeAgentJobsApiV1ProbeAgentsMeJobsGetRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
  });
  const api = new ProbeAgentsApi(config);

  const body = {
    // number (optional)
    limit: 56,
  } satisfies ListProbeAgentJobsApiV1ProbeAgentsMeJobsGetRequest;

  try {
    const data = await api.listProbeAgentJobsApiV1ProbeAgentsMeJobsGet(body);
    console.log(data);
  } catch (error) {
    console.error(error);
  }
}

// Run the test
example().catch(console.error);
```

### Parameters


| Name | Type | Description  | Notes |
|------------- | ------------- | ------------- | -------------|
| **limit** | `number` |  | [Optional] [Defaults to `20`] |

### Return type

[**Array&lt;ProbeAgentJobRead&gt;**](ProbeAgentJobRead.md)

### Authorization

[APIKeyHeader](../README.md#APIKeyHeader)

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Successful Response |  -  |
| **422** | Validation Error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## listProbeAgentsApiV1ProbeAgentsGet

> Array&lt;ProbeAgentRead&gt; listProbeAgentsApiV1ProbeAgentsGet()

List Probe Agents

### Example

```ts
import {
  Configuration,
  ProbeAgentsApi,
} from '@pulsegrid/sdk';
import type { ListProbeAgentsApiV1ProbeAgentsGetRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new ProbeAgentsApi(config);

  try {
    const data = await api.listProbeAgentsApiV1ProbeAgentsGet();
    console.log(data);
  } catch (error) {
    console.error(error);
  }
}

// Run the test
example().catch(console.error);
```

### Parameters

This endpoint does not need any parameter.

### Return type

[**Array&lt;ProbeAgentRead&gt;**](ProbeAgentRead.md)

### Authorization

[APIKeyHeader](../README.md#APIKeyHeader), [OAuth2PasswordBearer password](../README.md#OAuth2PasswordBearer-password)

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Successful Response |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## postProbeAgentResultApiV1ProbeAgentsMeResultsPost

> ProbeAgentResultCreated postProbeAgentResultApiV1ProbeAgentsMeResultsPost(probeAgentResultCreate)

Post Probe Agent Result

Agent-auth result ingestion (V16.3).  The monitor must exist in the agent\&#39;s org (404) and be assigned to *this* agent (403). The result is persisted as a &#x60;&#x60;CheckResult&#x60;&#x60; with &#x60;&#x60;region &#x3D; agent:&lt;agent_id&gt;&#x60;&#x60; and fed through the worker\&#39;s single-result apply path, so incidents, failure thresholds, maintenance/cascade suppression, alerts, webhooks and remediation behave identically to cloud checks; events are then dispatched exactly like the worker\&#39;s &#x60;&#x60;_process_monitor&#x60;&#x60; does. At-least-once with a monotonicity guard (#183): a &#x60;&#x60;checked_at&#x60;&#x60; older than the monitor\&#39;s last applied result is rejected (409) and an exact retry of the last applied result returns 200 with the original row\&#39;s identity without re-applying; only a strictly newer result creates a row.

### Example

```ts
import {
  Configuration,
  ProbeAgentsApi,
} from '@pulsegrid/sdk';
import type { PostProbeAgentResultApiV1ProbeAgentsMeResultsPostRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
  });
  const api = new ProbeAgentsApi(config);

  const body = {
    // ProbeAgentResultCreate
    probeAgentResultCreate: ...,
  } satisfies PostProbeAgentResultApiV1ProbeAgentsMeResultsPostRequest;

  try {
    const data = await api.postProbeAgentResultApiV1ProbeAgentsMeResultsPost(body);
    console.log(data);
  } catch (error) {
    console.error(error);
  }
}

// Run the test
example().catch(console.error);
```

### Parameters


| Name | Type | Description  | Notes |
|------------- | ------------- | ------------- | -------------|
| **probeAgentResultCreate** | [ProbeAgentResultCreate](ProbeAgentResultCreate.md) |  | |

### Return type

[**ProbeAgentResultCreated**](ProbeAgentResultCreated.md)

### Authorization

[APIKeyHeader](../README.md#APIKeyHeader)

### HTTP request headers

- **Content-Type**: `application/json`
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **201** | Successful Response |  -  |
| **422** | Validation Error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## probeAgentHeartbeatApiV1ProbeAgentsMeHeartbeatPost

> ProbeAgentHeartbeatResponse probeAgentHeartbeatApiV1ProbeAgentsMeHeartbeatPost()

Probe Agent Heartbeat

Agent-auth heartbeat: stamp last_seen_at (also stamped by the agent-auth dependency on every authenticated request).

### Example

```ts
import {
  Configuration,
  ProbeAgentsApi,
} from '@pulsegrid/sdk';
import type { ProbeAgentHeartbeatApiV1ProbeAgentsMeHeartbeatPostRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
  });
  const api = new ProbeAgentsApi(config);

  try {
    const data = await api.probeAgentHeartbeatApiV1ProbeAgentsMeHeartbeatPost();
    console.log(data);
  } catch (error) {
    console.error(error);
  }
}

// Run the test
example().catch(console.error);
```

### Parameters

This endpoint does not need any parameter.

### Return type

[**ProbeAgentHeartbeatResponse**](ProbeAgentHeartbeatResponse.md)

### Authorization

[APIKeyHeader](../README.md#APIKeyHeader)

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Successful Response |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## rotateProbeAgentSigningKeyApiV1ProbeAgentsAgentIdRotateSigningKeyPost

> ProbeAgentRotateResponse rotateProbeAgentSigningKeyApiV1ProbeAgentsAgentIdRotateSigningKeyPost(agentId)

Rotate Probe Agent Signing Key

Rotate a signed agent\&#39;s HMAC signing secret (show-once).  The previous key keeps verifying until &#x60;&#x60;previous_key_expires_at&#x60;&#x60; (grace window), then returns 401. Legacy agents and pending (un-enrolled) signed agents -&gt; 422. Audit metadata carries key ids only — never secret material.

### Example

```ts
import {
  Configuration,
  ProbeAgentsApi,
} from '@pulsegrid/sdk';
import type { RotateProbeAgentSigningKeyApiV1ProbeAgentsAgentIdRotateSigningKeyPostRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new ProbeAgentsApi(config);

  const body = {
    // number
    agentId: 56,
  } satisfies RotateProbeAgentSigningKeyApiV1ProbeAgentsAgentIdRotateSigningKeyPostRequest;

  try {
    const data = await api.rotateProbeAgentSigningKeyApiV1ProbeAgentsAgentIdRotateSigningKeyPost(body);
    console.log(data);
  } catch (error) {
    console.error(error);
  }
}

// Run the test
example().catch(console.error);
```

### Parameters


| Name | Type | Description  | Notes |
|------------- | ------------- | ------------- | -------------|
| **agentId** | `number` |  | [Defaults to `undefined`] |

### Return type

[**ProbeAgentRotateResponse**](ProbeAgentRotateResponse.md)

### Authorization

[APIKeyHeader](../README.md#APIKeyHeader), [OAuth2PasswordBearer password](../README.md#OAuth2PasswordBearer-password)

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **201** | Successful Response |  -  |
| **422** | Validation Error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## updateProbeAgentApiV1ProbeAgentsAgentIdPatch

> ProbeAgentRead updateProbeAgentApiV1ProbeAgentsAgentIdPatch(agentId, probeAgentUpdateRequest)

Update Probe Agent

### Example

```ts
import {
  Configuration,
  ProbeAgentsApi,
} from '@pulsegrid/sdk';
import type { UpdateProbeAgentApiV1ProbeAgentsAgentIdPatchRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new ProbeAgentsApi(config);

  const body = {
    // number
    agentId: 56,
    // ProbeAgentUpdateRequest
    probeAgentUpdateRequest: ...,
  } satisfies UpdateProbeAgentApiV1ProbeAgentsAgentIdPatchRequest;

  try {
    const data = await api.updateProbeAgentApiV1ProbeAgentsAgentIdPatch(body);
    console.log(data);
  } catch (error) {
    console.error(error);
  }
}

// Run the test
example().catch(console.error);
```

### Parameters


| Name | Type | Description  | Notes |
|------------- | ------------- | ------------- | -------------|
| **agentId** | `number` |  | [Defaults to `undefined`] |
| **probeAgentUpdateRequest** | [ProbeAgentUpdateRequest](ProbeAgentUpdateRequest.md) |  | |

### Return type

[**ProbeAgentRead**](ProbeAgentRead.md)

### Authorization

[APIKeyHeader](../README.md#APIKeyHeader), [OAuth2PasswordBearer password](../README.md#OAuth2PasswordBearer-password)

### HTTP request headers

- **Content-Type**: `application/json`
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Successful Response |  -  |
| **422** | Validation Error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)

