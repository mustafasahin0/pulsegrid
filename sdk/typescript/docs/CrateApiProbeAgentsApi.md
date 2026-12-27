# CrateApiProbeAgentsApi

All URIs are relative to *http://localhost*

| Method | HTTP request | Description |
|------------- | ------------- | -------------|
| [**createProbeAgent**](CrateApiProbeAgentsApi.md#createprobeagent) | **POST** /api/v1/probe-agents |  |
| [**deleteProbeAgent**](CrateApiProbeAgentsApi.md#deleteprobeagent) | **DELETE** /api/v1/probe-agents/{agent_id} |  |
| [**enrollProbeAgent**](CrateApiProbeAgentsApi.md#enrollprobeagent) | **POST** /api/v1/probe-agents/enroll |  |
| [**listProbeAgentJobs**](CrateApiProbeAgentsApi.md#listprobeagentjobs) | **GET** /api/v1/probe-agents/me/jobs |  |
| [**listProbeAgents**](CrateApiProbeAgentsApi.md#listprobeagents) | **GET** /api/v1/probe-agents |  |
| [**postProbeAgentResult**](CrateApiProbeAgentsApi.md#postprobeagentresult) | **POST** /api/v1/probe-agents/me/results |  |
| [**probeAgentHeartbeat**](CrateApiProbeAgentsApi.md#probeagentheartbeat) | **POST** /api/v1/probe-agents/me/heartbeat |  |
| [**rotateProbeAgentSigningKey**](CrateApiProbeAgentsApi.md#rotateprobeagentsigningkey) | **POST** /api/v1/probe-agents/{agent_id}/rotate-signing-key |  |
| [**updateProbeAgent**](CrateApiProbeAgentsApi.md#updateprobeagent) | **PATCH** /api/v1/probe-agents/{agent_id} |  |



## createProbeAgent

> any createProbeAgent(body)



### Example

```ts
import {
  Configuration,
  CrateApiProbeAgentsApi,
} from '@pulsegrid/sdk';
import type { CreateProbeAgentRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: ApiKeyHeader
    apiKey: "YOUR API KEY",
    // Configure HTTP bearer authorization: bearer_auth
    accessToken: "YOUR BEARER TOKEN",
  });
  const api = new CrateApiProbeAgentsApi(config);

  const body = {
    // any | Create probe agent request
    body: ...,
  } satisfies CreateProbeAgentRequest;

  try {
    const data = await api.createProbeAgent(body);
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
| **body** | `any` | Create probe agent request | |

### Return type

**any**

### Authorization

[ApiKeyHeader](../README.md#ApiKeyHeader), [bearer_auth](../README.md#bearer_auth)

### HTTP request headers

- **Content-Type**: `application/json`
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **201** | Create probe agent |  -  |
| **401** | Unauthorized |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## deleteProbeAgent

> deleteProbeAgent(agentId)



### Example

```ts
import {
  Configuration,
  CrateApiProbeAgentsApi,
} from '@pulsegrid/sdk';
import type { DeleteProbeAgentRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: ApiKeyHeader
    apiKey: "YOUR API KEY",
    // Configure HTTP bearer authorization: bearer_auth
    accessToken: "YOUR BEARER TOKEN",
  });
  const api = new CrateApiProbeAgentsApi(config);

  const body = {
    // number
    agentId: 56,
  } satisfies DeleteProbeAgentRequest;

  try {
    const data = await api.deleteProbeAgent(body);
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

[ApiKeyHeader](../README.md#ApiKeyHeader), [bearer_auth](../README.md#bearer_auth)

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: Not defined


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **204** | Delete probe agent |  -  |
| **401** | Unauthorized |  -  |
| **404** | Resource not found |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## enrollProbeAgent

> ProbeAgentEnrolled enrollProbeAgent(body)



### Example

```ts
import {
  Configuration,
  CrateApiProbeAgentsApi,
} from '@pulsegrid/sdk';
import type { EnrollProbeAgentRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const api = new CrateApiProbeAgentsApi();

  const body = {
    // any | Enroll probe agent request
    body: ...,
  } satisfies EnrollProbeAgentRequest;

  try {
    const data = await api.enrollProbeAgent(body);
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
| **body** | `any` | Enroll probe agent request | |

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
| **201** | Enroll probe agent |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## listProbeAgentJobs

> Array&lt;ProbeAgentJobRead&gt; listProbeAgentJobs(body)



### Example

```ts
import {
  Configuration,
  CrateApiProbeAgentsApi,
} from '@pulsegrid/sdk';
import type { ListProbeAgentJobsRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const api = new CrateApiProbeAgentsApi();

  const body = {
    // any | List probe agent jobs request
    body: ...,
  } satisfies ListProbeAgentJobsRequest;

  try {
    const data = await api.listProbeAgentJobs(body);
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
| **body** | `any` | List probe agent jobs request | |

### Return type

[**Array&lt;ProbeAgentJobRead&gt;**](ProbeAgentJobRead.md)

### Authorization

No authorization required

### HTTP request headers

- **Content-Type**: `application/json`
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | List probe agent jobs |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## listProbeAgents

> Array&lt;ProbeAgentRead&gt; listProbeAgents()



### Example

```ts
import {
  Configuration,
  CrateApiProbeAgentsApi,
} from '@pulsegrid/sdk';
import type { ListProbeAgentsRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: ApiKeyHeader
    apiKey: "YOUR API KEY",
    // Configure HTTP bearer authorization: bearer_auth
    accessToken: "YOUR BEARER TOKEN",
  });
  const api = new CrateApiProbeAgentsApi(config);

  try {
    const data = await api.listProbeAgents();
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

[ApiKeyHeader](../README.md#ApiKeyHeader), [bearer_auth](../README.md#bearer_auth)

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | List probe agents |  -  |
| **401** | Unauthorized |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## postProbeAgentResult

> ProbeAgentResultCreated postProbeAgentResult(body)



### Example

```ts
import {
  Configuration,
  CrateApiProbeAgentsApi,
} from '@pulsegrid/sdk';
import type { PostProbeAgentResultRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const api = new CrateApiProbeAgentsApi();

  const body = {
    // any | Post probe agent result request
    body: ...,
  } satisfies PostProbeAgentResultRequest;

  try {
    const data = await api.postProbeAgentResult(body);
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
| **body** | `any` | Post probe agent result request | |

### Return type

[**ProbeAgentResultCreated**](ProbeAgentResultCreated.md)

### Authorization

No authorization required

### HTTP request headers

- **Content-Type**: `application/json`
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **201** | Post probe agent result |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## probeAgentHeartbeat

> ProbeAgentHeartbeatResponse probeAgentHeartbeat(body)



### Example

```ts
import {
  Configuration,
  CrateApiProbeAgentsApi,
} from '@pulsegrid/sdk';
import type { ProbeAgentHeartbeatRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const api = new CrateApiProbeAgentsApi();

  const body = {
    // any | Probe agent heartbeat request
    body: ...,
  } satisfies ProbeAgentHeartbeatRequest;

  try {
    const data = await api.probeAgentHeartbeat(body);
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
| **body** | `any` | Probe agent heartbeat request | |

### Return type

[**ProbeAgentHeartbeatResponse**](ProbeAgentHeartbeatResponse.md)

### Authorization

No authorization required

### HTTP request headers

- **Content-Type**: `application/json`
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **201** | Probe agent heartbeat |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## rotateProbeAgentSigningKey

> ProbeAgentRotateResponse rotateProbeAgentSigningKey(agentId)



### Example

```ts
import {
  Configuration,
  CrateApiProbeAgentsApi,
} from '@pulsegrid/sdk';
import type { RotateProbeAgentSigningKeyRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: ApiKeyHeader
    apiKey: "YOUR API KEY",
    // Configure HTTP bearer authorization: bearer_auth
    accessToken: "YOUR BEARER TOKEN",
  });
  const api = new CrateApiProbeAgentsApi(config);

  const body = {
    // number
    agentId: 56,
  } satisfies RotateProbeAgentSigningKeyRequest;

  try {
    const data = await api.rotateProbeAgentSigningKey(body);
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

[ApiKeyHeader](../README.md#ApiKeyHeader), [bearer_auth](../README.md#bearer_auth)

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **201** | Rotate probe agent signing key |  -  |
| **401** | Unauthorized |  -  |
| **404** | Resource not found |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## updateProbeAgent

> ProbeAgentRead updateProbeAgent(agentId, body)



### Example

```ts
import {
  Configuration,
  CrateApiProbeAgentsApi,
} from '@pulsegrid/sdk';
import type { UpdateProbeAgentRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: ApiKeyHeader
    apiKey: "YOUR API KEY",
    // Configure HTTP bearer authorization: bearer_auth
    accessToken: "YOUR BEARER TOKEN",
  });
  const api = new CrateApiProbeAgentsApi(config);

  const body = {
    // number
    agentId: 56,
    // any | Update probe agent request
    body: ...,
  } satisfies UpdateProbeAgentRequest;

  try {
    const data = await api.updateProbeAgent(body);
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
| **body** | `any` | Update probe agent request | |

### Return type

[**ProbeAgentRead**](ProbeAgentRead.md)

### Authorization

[ApiKeyHeader](../README.md#ApiKeyHeader), [bearer_auth](../README.md#bearer_auth)

### HTTP request headers

- **Content-Type**: `application/json`
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Update probe agent |  -  |
| **401** | Unauthorized |  -  |
| **404** | Resource not found |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)

