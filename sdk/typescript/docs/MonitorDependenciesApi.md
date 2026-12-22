# MonitorDependenciesApi

All URIs are relative to *http://localhost*

| Method | HTTP request | Description |
|------------- | ------------- | -------------|
| [**createMonitorDependencyApiV1MonitorsMonitorIdDependenciesPost**](MonitorDependenciesApi.md#createmonitordependencyapiv1monitorsmonitoriddependenciespost) | **POST** /api/v1/monitors/{monitor_id}/dependencies | Create Monitor Dependency |
| [**deleteMonitorDependencyApiV1MonitorsMonitorIdDependenciesDelete**](MonitorDependenciesApi.md#deletemonitordependencyapiv1monitorsmonitoriddependenciesdelete) | **DELETE** /api/v1/monitors/{monitor_id}/dependencies | Delete Monitor Dependency |
| [**listMonitorDependenciesApiV1MonitorsMonitorIdDependenciesGet**](MonitorDependenciesApi.md#listmonitordependenciesapiv1monitorsmonitoriddependenciesget) | **GET** /api/v1/monitors/{monitor_id}/dependencies | List Monitor Dependencies |
| [**monitorDependencyGraphApiV1MonitorDependenciesGraphGet**](MonitorDependenciesApi.md#monitordependencygraphapiv1monitordependenciesgraphget) | **GET** /api/v1/monitor-dependencies/graph | Monitor Dependency Graph |



## createMonitorDependencyApiV1MonitorsMonitorIdDependenciesPost

> MonitorDependencyRead createMonitorDependencyApiV1MonitorsMonitorIdDependenciesPost(monitorId, monitorDependencyCreateRequest)

Create Monitor Dependency

Record that &#x60;&#x60;monitor_id&#x60;&#x60; depends on &#x60;&#x60;body.depends_on_monitor_id&#x60;&#x60;.  Self-dependencies and edges that would close a cycle are rejected with 422; duplicate edges with 409; a target monitor outside the org with 404.  Concurrent duplicate creates are race-safe (#150): the INSERT runs inside a SAVEPOINT, so the loser of a check-then-insert race collides on &#x60;&#x60;uq_monitor_dependencies_pair&#x60;&#x60;, rolls back only its own insert, and returns the same 409 a sequential second create gets — never an unhandled IntegrityError 500.

### Example

```ts
import {
  Configuration,
  MonitorDependenciesApi,
} from '@pulsegrid/sdk';
import type { CreateMonitorDependencyApiV1MonitorsMonitorIdDependenciesPostRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new MonitorDependenciesApi(config);

  const body = {
    // number
    monitorId: 56,
    // MonitorDependencyCreateRequest
    monitorDependencyCreateRequest: ...,
  } satisfies CreateMonitorDependencyApiV1MonitorsMonitorIdDependenciesPostRequest;

  try {
    const data = await api.createMonitorDependencyApiV1MonitorsMonitorIdDependenciesPost(body);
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
| **monitorDependencyCreateRequest** | [MonitorDependencyCreateRequest](MonitorDependencyCreateRequest.md) |  | |

### Return type

[**MonitorDependencyRead**](MonitorDependencyRead.md)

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


## deleteMonitorDependencyApiV1MonitorsMonitorIdDependenciesDelete

> deleteMonitorDependencyApiV1MonitorsMonitorIdDependenciesDelete(monitorId, dependsOnMonitorId)

Delete Monitor Dependency

Remove the edge &#x60;&#x60;monitor_id → depends_on_monitor_id&#x60;&#x60; (404 when the edge doesn\&#39;t exist in this org).

### Example

```ts
import {
  Configuration,
  MonitorDependenciesApi,
} from '@pulsegrid/sdk';
import type { DeleteMonitorDependencyApiV1MonitorsMonitorIdDependenciesDeleteRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new MonitorDependenciesApi(config);

  const body = {
    // number
    monitorId: 56,
    // number
    dependsOnMonitorId: 56,
  } satisfies DeleteMonitorDependencyApiV1MonitorsMonitorIdDependenciesDeleteRequest;

  try {
    const data = await api.deleteMonitorDependencyApiV1MonitorsMonitorIdDependenciesDelete(body);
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
| **dependsOnMonitorId** | `number` |  | [Defaults to `undefined`] |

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


## listMonitorDependenciesApiV1MonitorsMonitorIdDependenciesGet

> MonitorDependencyList listMonitorDependenciesApiV1MonitorsMonitorIdDependenciesGet(monitorId)

List Monitor Dependencies

Both directions for one monitor: &#x60;&#x60;depends_on&#x60;&#x60; (upstream) and &#x60;&#x60;used_by&#x60;&#x60; (downstream), each edge enriched with names + the depended-on monitor\&#39;s current status.

### Example

```ts
import {
  Configuration,
  MonitorDependenciesApi,
} from '@pulsegrid/sdk';
import type { ListMonitorDependenciesApiV1MonitorsMonitorIdDependenciesGetRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new MonitorDependenciesApi(config);

  const body = {
    // number
    monitorId: 56,
  } satisfies ListMonitorDependenciesApiV1MonitorsMonitorIdDependenciesGetRequest;

  try {
    const data = await api.listMonitorDependenciesApiV1MonitorsMonitorIdDependenciesGet(body);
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

[APIKeyHeader](../README.md#APIKeyHeader), [OAuth2PasswordBearer password](../README.md#OAuth2PasswordBearer-password)

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Successful Response |  -  |
| **422** | Validation Error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## monitorDependencyGraphApiV1MonitorDependenciesGraphGet

> MonitorDependencyGraph monitorDependencyGraphApiV1MonitorDependenciesGraphGet()

Monitor Dependency Graph

Org-wide dependency graph: every monitor referenced by at least one edge (with name, current status and paused flag) plus the raw directed edges. Monitors with no dependencies are omitted.

### Example

```ts
import {
  Configuration,
  MonitorDependenciesApi,
} from '@pulsegrid/sdk';
import type { MonitorDependencyGraphApiV1MonitorDependenciesGraphGetRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new MonitorDependenciesApi(config);

  try {
    const data = await api.monitorDependencyGraphApiV1MonitorDependenciesGraphGet();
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

[APIKeyHeader](../README.md#APIKeyHeader), [OAuth2PasswordBearer password](../README.md#OAuth2PasswordBearer-password)

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Successful Response |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)

