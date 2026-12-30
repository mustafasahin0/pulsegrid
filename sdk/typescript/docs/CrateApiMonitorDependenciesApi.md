# CrateApiMonitorDependenciesApi

All URIs are relative to *http://localhost*

| Method | HTTP request | Description |
|------------- | ------------- | -------------|
| [**createMonitorDependency**](CrateApiMonitorDependenciesApi.md#createmonitordependency) | **POST** /api/v1/monitors/{monitor_id}/dependencies |  |
| [**deleteMonitorDependency**](CrateApiMonitorDependenciesApi.md#deletemonitordependency) | **DELETE** /api/v1/monitors/{monitor_id}/dependencies |  |
| [**listMonitorDependencies**](CrateApiMonitorDependenciesApi.md#listmonitordependencies) | **GET** /api/v1/monitors/{monitor_id}/dependencies |  |
| [**monitorDependencyGraph**](CrateApiMonitorDependenciesApi.md#monitordependencygraph) | **GET** /api/v1/monitor-dependencies/graph |  |
| [**monitorDependencySuggestions**](CrateApiMonitorDependenciesApi.md#monitordependencysuggestions) | **GET** /api/v1/monitor-dependencies/suggestions | Read-only, computed dependency suggestions for the org. Emits only stated, inspectable signals — a shared service first, then a shared host — for ordered pairs that have no existing edge in either direction considered (an existing edge in the same direction suppresses the suggestion; the reverse direction stays suggestible and the copilot\&#39;s cycle check is the write-time guard). Deterministic order by &#x60;(monitor_id, depends_on_monitor_id)&#x60;, capped at 50. Never stored, never auto-applied, no audit, no cycle check. |



## createMonitorDependency

> createMonitorDependency(monitorId, body)



### Example

```ts
import {
  Configuration,
  CrateApiMonitorDependenciesApi,
} from '@pulsegrid/sdk';
import type { CreateMonitorDependencyRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: ApiKeyHeader
    apiKey: "YOUR API KEY",
    // Configure HTTP bearer authorization: bearer_auth
    accessToken: "YOUR BEARER TOKEN",
  });
  const api = new CrateApiMonitorDependenciesApi(config);

  const body = {
    // number
    monitorId: 56,
    // any | Create monitor dependency request
    body: ...,
  } satisfies CreateMonitorDependencyRequest;

  try {
    const data = await api.createMonitorDependency(body);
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
| **monitorId** | `number` |  | [Defaults to `undefined`] |
| **body** | `any` | Create monitor dependency request | |

### Return type

`void` (Empty response body)

### Authorization

[ApiKeyHeader](../README.md#ApiKeyHeader), [bearer_auth](../README.md#bearer_auth)

### HTTP request headers

- **Content-Type**: `application/json`
- **Accept**: Not defined


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **401** | Unauthorized |  -  |
| **403** | Requires a writer role |  -  |
| **404** | Resource not found |  -  |
| **410** | Manual dependency creation is deprecated; use the AI copilot |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## deleteMonitorDependency

> deleteMonitorDependency(monitorId)



### Example

```ts
import {
  Configuration,
  CrateApiMonitorDependenciesApi,
} from '@pulsegrid/sdk';
import type { DeleteMonitorDependencyRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: ApiKeyHeader
    apiKey: "YOUR API KEY",
    // Configure HTTP bearer authorization: bearer_auth
    accessToken: "YOUR BEARER TOKEN",
  });
  const api = new CrateApiMonitorDependenciesApi(config);

  const body = {
    // number
    monitorId: 56,
  } satisfies DeleteMonitorDependencyRequest;

  try {
    const data = await api.deleteMonitorDependency(body);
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
| **monitorId** | `number` |  | [Defaults to `undefined`] |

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
| **401** | Unauthorized |  -  |
| **403** | Requires a writer role |  -  |
| **404** | Resource not found |  -  |
| **410** | Manual dependency deletion is deprecated; use the AI copilot |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## listMonitorDependencies

> MonitorDependencyList listMonitorDependencies(monitorId)



### Example

```ts
import {
  Configuration,
  CrateApiMonitorDependenciesApi,
} from '@pulsegrid/sdk';
import type { ListMonitorDependenciesRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: ApiKeyHeader
    apiKey: "YOUR API KEY",
    // Configure HTTP bearer authorization: bearer_auth
    accessToken: "YOUR BEARER TOKEN",
  });
  const api = new CrateApiMonitorDependenciesApi(config);

  const body = {
    // number
    monitorId: 56,
  } satisfies ListMonitorDependenciesRequest;

  try {
    const data = await api.listMonitorDependencies(body);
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
| **monitorId** | `number` |  | [Defaults to `undefined`] |

### Return type

[**MonitorDependencyList**](MonitorDependencyList.md)

### Authorization

[ApiKeyHeader](../README.md#ApiKeyHeader), [bearer_auth](../README.md#bearer_auth)

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | List monitor dependencies |  -  |
| **401** | Unauthorized |  -  |
| **404** | Resource not found |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## monitorDependencyGraph

> MonitorDependencyGraph monitorDependencyGraph()



### Example

```ts
import {
  Configuration,
  CrateApiMonitorDependenciesApi,
} from '@pulsegrid/sdk';
import type { MonitorDependencyGraphRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: ApiKeyHeader
    apiKey: "YOUR API KEY",
    // Configure HTTP bearer authorization: bearer_auth
    accessToken: "YOUR BEARER TOKEN",
  });
  const api = new CrateApiMonitorDependenciesApi(config);

  try {
    const data = await api.monitorDependencyGraph();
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

[**MonitorDependencyGraph**](MonitorDependencyGraph.md)

### Authorization

[ApiKeyHeader](../README.md#ApiKeyHeader), [bearer_auth](../README.md#bearer_auth)

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Monitor dependency graph |  -  |
| **401** | Unauthorized |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## monitorDependencySuggestions

> Array&lt;MonitorDependencySuggestion&gt; monitorDependencySuggestions()

Read-only, computed dependency suggestions for the org. Emits only stated, inspectable signals — a shared service first, then a shared host — for ordered pairs that have no existing edge in either direction considered (an existing edge in the same direction suppresses the suggestion; the reverse direction stays suggestible and the copilot\&#39;s cycle check is the write-time guard). Deterministic order by &#x60;(monitor_id, depends_on_monitor_id)&#x60;, capped at 50. Never stored, never auto-applied, no audit, no cycle check.

### Example

```ts
import {
  Configuration,
  CrateApiMonitorDependenciesApi,
} from '@pulsegrid/sdk';
import type { MonitorDependencySuggestionsRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: ApiKeyHeader
    apiKey: "YOUR API KEY",
    // Configure HTTP bearer authorization: bearer_auth
    accessToken: "YOUR BEARER TOKEN",
  });
  const api = new CrateApiMonitorDependenciesApi(config);

  try {
    const data = await api.monitorDependencySuggestions();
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

[**Array&lt;MonitorDependencySuggestion&gt;**](MonitorDependencySuggestion.md)

### Authorization

[ApiKeyHeader](../README.md#ApiKeyHeader), [bearer_auth](../README.md#bearer_auth)

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Suggested monitor dependencies |  -  |
| **401** | Unauthorized |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)

