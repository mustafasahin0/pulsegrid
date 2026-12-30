# CrateApiMonitorRevisionsApi

All URIs are relative to *http://localhost*

| Method | HTTP request | Description |
|------------- | ------------- | -------------|
| [**diffRevisions**](CrateApiMonitorRevisionsApi.md#diffrevisions) | **GET** /api/v1/monitors/{monitor_id}/revisions/diff |  |
| [**getRevision**](CrateApiMonitorRevisionsApi.md#getrevision) | **GET** /api/v1/monitors/{monitor_id}/revisions/{revision_id} |  |
| [**listRevisions**](CrateApiMonitorRevisionsApi.md#listrevisions) | **GET** /api/v1/monitors/{monitor_id}/revisions |  |
| [**restoreRevision**](CrateApiMonitorRevisionsApi.md#restorerevision) | **POST** /api/v1/monitors/{monitor_id}/revisions/{revision_id}/restore | Restore one revision over its monitor, revalidating the snapshot against the effective row. Mirrors &#x60;restore_revision&#x60; in the Python router. Session callers get 410 (use the AI copilot); API-key callers restore normally. |



## diffRevisions

> RevisionDiffResponse diffRevisions(monitorId)



### Example

```ts
import {
  Configuration,
  CrateApiMonitorRevisionsApi,
} from '@pulsegrid/sdk';
import type { DiffRevisionsRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: ApiKeyHeader
    apiKey: "YOUR API KEY",
    // Configure HTTP bearer authorization: bearer_auth
    accessToken: "YOUR BEARER TOKEN",
  });
  const api = new CrateApiMonitorRevisionsApi(config);

  const body = {
    // number
    monitorId: 56,
  } satisfies DiffRevisionsRequest;

  try {
    const data = await api.diffRevisions(body);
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

[**RevisionDiffResponse**](RevisionDiffResponse.md)

### Authorization

[ApiKeyHeader](../README.md#ApiKeyHeader), [bearer_auth](../README.md#bearer_auth)

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Diff revisions |  -  |
| **401** | Unauthorized |  -  |
| **404** | Resource not found |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## getRevision

> MonitorRevisionRead getRevision(monitorId, revisionId)



### Example

```ts
import {
  Configuration,
  CrateApiMonitorRevisionsApi,
} from '@pulsegrid/sdk';
import type { GetRevisionRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: ApiKeyHeader
    apiKey: "YOUR API KEY",
    // Configure HTTP bearer authorization: bearer_auth
    accessToken: "YOUR BEARER TOKEN",
  });
  const api = new CrateApiMonitorRevisionsApi(config);

  const body = {
    // number
    monitorId: 56,
    // number
    revisionId: 56,
  } satisfies GetRevisionRequest;

  try {
    const data = await api.getRevision(body);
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
| **revisionId** | `number` |  | [Defaults to `undefined`] |

### Return type

[**MonitorRevisionRead**](MonitorRevisionRead.md)

### Authorization

[ApiKeyHeader](../README.md#ApiKeyHeader), [bearer_auth](../README.md#bearer_auth)

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Get revision |  -  |
| **401** | Unauthorized |  -  |
| **404** | Resource not found |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## listRevisions

> Array&lt;MonitorRevisionRead&gt; listRevisions(monitorId)



### Example

```ts
import {
  Configuration,
  CrateApiMonitorRevisionsApi,
} from '@pulsegrid/sdk';
import type { ListRevisionsRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: ApiKeyHeader
    apiKey: "YOUR API KEY",
    // Configure HTTP bearer authorization: bearer_auth
    accessToken: "YOUR BEARER TOKEN",
  });
  const api = new CrateApiMonitorRevisionsApi(config);

  const body = {
    // number
    monitorId: 56,
  } satisfies ListRevisionsRequest;

  try {
    const data = await api.listRevisions(body);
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

[**Array&lt;MonitorRevisionRead&gt;**](MonitorRevisionRead.md)

### Authorization

[ApiKeyHeader](../README.md#ApiKeyHeader), [bearer_auth](../README.md#bearer_auth)

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | List revisions |  -  |
| **401** | Unauthorized |  -  |
| **404** | Resource not found |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## restoreRevision

> MonitorRead restoreRevision(monitorId, revisionId)

Restore one revision over its monitor, revalidating the snapshot against the effective row. Mirrors &#x60;restore_revision&#x60; in the Python router. Session callers get 410 (use the AI copilot); API-key callers restore normally.

### Example

```ts
import {
  Configuration,
  CrateApiMonitorRevisionsApi,
} from '@pulsegrid/sdk';
import type { RestoreRevisionRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: ApiKeyHeader
    apiKey: "YOUR API KEY",
    // Configure HTTP bearer authorization: bearer_auth
    accessToken: "YOUR BEARER TOKEN",
  });
  const api = new CrateApiMonitorRevisionsApi(config);

  const body = {
    // number
    monitorId: 56,
    // number
    revisionId: 56,
  } satisfies RestoreRevisionRequest;

  try {
    const data = await api.restoreRevision(body);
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
| **revisionId** | `number` |  | [Defaults to `undefined`] |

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
| **200** | Monitor restored from the revision (API-key callers only) |  -  |
| **401** | Unauthorized |  -  |
| **403** | Forbidden |  -  |
| **404** | Monitor or revision not found |  -  |
| **409** | Name conflict or revision race |  -  |
| **410** | Manual revision restore is deprecated for session callers; use the AI copilot |  -  |
| **422** | Invalid revision snapshot |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)

