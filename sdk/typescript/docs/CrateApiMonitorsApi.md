# CrateApiMonitorsApi

All URIs are relative to *http://localhost*

| Method | HTTP request | Description |
|------------- | ------------- | -------------|
| [**bulkMonitors**](CrateApiMonitorsApi.md#bulkmonitors) | **POST** /api/v1/monitors/bulk | Bulk monitor actions. UI-only surface (the Terraform provider does not call it), so session-authenticated callers get 410 before any body parsing; API-key callers keep full access. |
| [**checkNow**](CrateApiMonitorsApi.md#checknow) | **POST** /api/v1/monitors/{monitor_id}/check-now |  |
| [**createMonitor**](CrateApiMonitorsApi.md#createmonitor) | **POST** /api/v1/monitors | Create a monitor. Session-authenticated callers get 410 before any body parsing or insert; API-key callers (Terraform) create normally. |
| [**deleteMonitor**](CrateApiMonitorsApi.md#deletemonitor) | **DELETE** /api/v1/monitors/{monitor_id} |  |
| [**getMonitor**](CrateApiMonitorsApi.md#getmonitor) | **GET** /api/v1/monitors/{monitor_id} |  |
| [**listMonitors**](CrateApiMonitorsApi.md#listmonitors) | **GET** /api/v1/monitors |  |
| [**monitorHistory**](CrateApiMonitorsApi.md#monitorhistory) | **GET** /api/v1/monitors/{monitor_id}/history |  |
| [**monitorMetrics**](CrateApiMonitorsApi.md#monitormetrics) | **GET** /api/v1/monitors/{monitor_id}/metrics |  |
| [**monitorStats**](CrateApiMonitorsApi.md#monitorstats) | **GET** /api/v1/monitors/{monitor_id}/stats |  |
| [**updateMonitor**](CrateApiMonitorsApi.md#updatemonitor) | **PATCH** /api/v1/monitors/{monitor_id} |  |



## bulkMonitors

> MonitorBulkResult bulkMonitors(body)

Bulk monitor actions. UI-only surface (the Terraform provider does not call it), so session-authenticated callers get 410 before any body parsing; API-key callers keep full access.

### Example

```ts
import {
  Configuration,
  CrateApiMonitorsApi,
} from '@pulsegrid/sdk';
import type { BulkMonitorsRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: ApiKeyHeader
    apiKey: "YOUR API KEY",
    // Configure HTTP bearer authorization: bearer_auth
    accessToken: "YOUR BEARER TOKEN",
  });
  const api = new CrateApiMonitorsApi(config);

  const body = {
    // any | Bulk monitors request
    body: ...,
  } satisfies BulkMonitorsRequest;

  try {
    const data = await api.bulkMonitors(body);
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
| **body** | `any` | Bulk monitors request | |

### Return type

[**MonitorBulkResult**](MonitorBulkResult.md)

### Authorization

[ApiKeyHeader](../README.md#ApiKeyHeader), [bearer_auth](../README.md#bearer_auth)

### HTTP request headers

- **Content-Type**: `application/json`
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **201** | Bulk monitors (API-key callers only) |  -  |
| **401** | Unauthorized |  -  |
| **403** | Requires a writer role |  -  |
| **410** | Manual bulk monitor actions are deprecated for session callers; use the AI copilot |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## checkNow

> CheckResultRead checkNow(monitorId)



### Example

```ts
import {
  Configuration,
  CrateApiMonitorsApi,
} from '@pulsegrid/sdk';
import type { CheckNowRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: ApiKeyHeader
    apiKey: "YOUR API KEY",
    // Configure HTTP bearer authorization: bearer_auth
    accessToken: "YOUR BEARER TOKEN",
  });
  const api = new CrateApiMonitorsApi(config);

  const body = {
    // number
    monitorId: 56,
  } satisfies CheckNowRequest;

  try {
    const data = await api.checkNow(body);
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

[**CheckResultRead**](CheckResultRead.md)

### Authorization

[ApiKeyHeader](../README.md#ApiKeyHeader), [bearer_auth](../README.md#bearer_auth)

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **201** | Check now |  -  |
| **401** | Unauthorized |  -  |
| **404** | Resource not found |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## createMonitor

> MonitorRead createMonitor(body)

Create a monitor. Session-authenticated callers get 410 before any body parsing or insert; API-key callers (Terraform) create normally.

### Example

```ts
import {
  Configuration,
  CrateApiMonitorsApi,
} from '@pulsegrid/sdk';
import type { CreateMonitorRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: ApiKeyHeader
    apiKey: "YOUR API KEY",
    // Configure HTTP bearer authorization: bearer_auth
    accessToken: "YOUR BEARER TOKEN",
  });
  const api = new CrateApiMonitorsApi(config);

  const body = {
    // any | Create monitor request
    body: ...,
  } satisfies CreateMonitorRequest;

  try {
    const data = await api.createMonitor(body);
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
| **body** | `any` | Create monitor request | |

### Return type

[**MonitorRead**](MonitorRead.md)

### Authorization

[ApiKeyHeader](../README.md#ApiKeyHeader), [bearer_auth](../README.md#bearer_auth)

### HTTP request headers

- **Content-Type**: `application/json`
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **201** | Create monitor (API-key callers only) |  -  |
| **401** | Unauthorized |  -  |
| **403** | Requires a writer role |  -  |
| **410** | Manual monitor creation is deprecated for session callers; use the AI copilot |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## deleteMonitor

> deleteMonitor(monitorId)



### Example

```ts
import {
  Configuration,
  CrateApiMonitorsApi,
} from '@pulsegrid/sdk';
import type { DeleteMonitorRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: ApiKeyHeader
    apiKey: "YOUR API KEY",
    // Configure HTTP bearer authorization: bearer_auth
    accessToken: "YOUR BEARER TOKEN",
  });
  const api = new CrateApiMonitorsApi(config);

  const body = {
    // number
    monitorId: 56,
  } satisfies DeleteMonitorRequest;

  try {
    const data = await api.deleteMonitor(body);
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
| **204** | Delete monitor (API-key callers only) |  -  |
| **401** | Unauthorized |  -  |
| **403** | Requires a writer role |  -  |
| **404** | Resource not found |  -  |
| **410** | Manual monitor deletion is deprecated for session callers; use the AI copilot |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## getMonitor

> MonitorRead getMonitor(monitorId)



### Example

```ts
import {
  Configuration,
  CrateApiMonitorsApi,
} from '@pulsegrid/sdk';
import type { GetMonitorRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: ApiKeyHeader
    apiKey: "YOUR API KEY",
    // Configure HTTP bearer authorization: bearer_auth
    accessToken: "YOUR BEARER TOKEN",
  });
  const api = new CrateApiMonitorsApi(config);

  const body = {
    // number
    monitorId: 56,
  } satisfies GetMonitorRequest;

  try {
    const data = await api.getMonitor(body);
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

[**MonitorRead**](MonitorRead.md)

### Authorization

[ApiKeyHeader](../README.md#ApiKeyHeader), [bearer_auth](../README.md#bearer_auth)

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Get monitor |  -  |
| **401** | Unauthorized |  -  |
| **404** | Resource not found |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## listMonitors

> Array&lt;MonitorRead&gt; listMonitors()



### Example

```ts
import {
  Configuration,
  CrateApiMonitorsApi,
} from '@pulsegrid/sdk';
import type { ListMonitorsRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: ApiKeyHeader
    apiKey: "YOUR API KEY",
    // Configure HTTP bearer authorization: bearer_auth
    accessToken: "YOUR BEARER TOKEN",
  });
  const api = new CrateApiMonitorsApi(config);

  try {
    const data = await api.listMonitors();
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

[**Array&lt;MonitorRead&gt;**](MonitorRead.md)

### Authorization

[ApiKeyHeader](../README.md#ApiKeyHeader), [bearer_auth](../README.md#bearer_auth)

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | List monitors |  -  |
| **401** | Unauthorized |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## monitorHistory

> Array&lt;CheckResultRead&gt; monitorHistory(monitorId)



### Example

```ts
import {
  Configuration,
  CrateApiMonitorsApi,
} from '@pulsegrid/sdk';
import type { MonitorHistoryRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: ApiKeyHeader
    apiKey: "YOUR API KEY",
    // Configure HTTP bearer authorization: bearer_auth
    accessToken: "YOUR BEARER TOKEN",
  });
  const api = new CrateApiMonitorsApi(config);

  const body = {
    // number
    monitorId: 56,
  } satisfies MonitorHistoryRequest;

  try {
    const data = await api.monitorHistory(body);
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

[**Array&lt;CheckResultRead&gt;**](CheckResultRead.md)

### Authorization

[ApiKeyHeader](../README.md#ApiKeyHeader), [bearer_auth](../README.md#bearer_auth)

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Monitor history |  -  |
| **401** | Unauthorized |  -  |
| **404** | Resource not found |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## monitorMetrics

> MonitorMetrics monitorMetrics(monitorId)



### Example

```ts
import {
  Configuration,
  CrateApiMonitorsApi,
} from '@pulsegrid/sdk';
import type { MonitorMetricsRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: ApiKeyHeader
    apiKey: "YOUR API KEY",
    // Configure HTTP bearer authorization: bearer_auth
    accessToken: "YOUR BEARER TOKEN",
  });
  const api = new CrateApiMonitorsApi(config);

  const body = {
    // number
    monitorId: 56,
  } satisfies MonitorMetricsRequest;

  try {
    const data = await api.monitorMetrics(body);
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

[**MonitorMetrics**](MonitorMetrics.md)

### Authorization

[ApiKeyHeader](../README.md#ApiKeyHeader), [bearer_auth](../README.md#bearer_auth)

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Monitor metrics |  -  |
| **401** | Unauthorized |  -  |
| **404** | Resource not found |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## monitorStats

> MonitorStats monitorStats(monitorId)



### Example

```ts
import {
  Configuration,
  CrateApiMonitorsApi,
} from '@pulsegrid/sdk';
import type { MonitorStatsRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: ApiKeyHeader
    apiKey: "YOUR API KEY",
    // Configure HTTP bearer authorization: bearer_auth
    accessToken: "YOUR BEARER TOKEN",
  });
  const api = new CrateApiMonitorsApi(config);

  const body = {
    // number
    monitorId: 56,
  } satisfies MonitorStatsRequest;

  try {
    const data = await api.monitorStats(body);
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

[**MonitorStats**](MonitorStats.md)

### Authorization

[ApiKeyHeader](../README.md#ApiKeyHeader), [bearer_auth](../README.md#bearer_auth)

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Monitor stats |  -  |
| **401** | Unauthorized |  -  |
| **404** | Resource not found |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## updateMonitor

> MonitorRead updateMonitor(monitorId, body)



### Example

```ts
import {
  Configuration,
  CrateApiMonitorsApi,
} from '@pulsegrid/sdk';
import type { UpdateMonitorRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: ApiKeyHeader
    apiKey: "YOUR API KEY",
    // Configure HTTP bearer authorization: bearer_auth
    accessToken: "YOUR BEARER TOKEN",
  });
  const api = new CrateApiMonitorsApi(config);

  const body = {
    // number
    monitorId: 56,
    // any | Update monitor request
    body: ...,
  } satisfies UpdateMonitorRequest;

  try {
    const data = await api.updateMonitor(body);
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
| **body** | `any` | Update monitor request | |

### Return type

[**MonitorRead**](MonitorRead.md)

### Authorization

[ApiKeyHeader](../README.md#ApiKeyHeader), [bearer_auth](../README.md#bearer_auth)

### HTTP request headers

- **Content-Type**: `application/json`
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Update monitor (API-key callers only) |  -  |
| **401** | Unauthorized |  -  |
| **403** | Requires a writer role |  -  |
| **404** | Resource not found |  -  |
| **410** | Manual monitor edits are deprecated for session callers; use the AI copilot |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)

