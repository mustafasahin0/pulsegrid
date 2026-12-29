# CrateApiMaintenanceApi

All URIs are relative to *http://localhost*

| Method | HTTP request | Description |
|------------- | ------------- | -------------|
| [**createMaintenanceWindow**](CrateApiMaintenanceApi.md#createmaintenancewindow) | **POST** /api/v1/maintenance-windows | Create a maintenance window. Session-authenticated callers get 410 before any body parsing or insert; API-key callers (Terraform) create normally. The copilot bypasses this gate via &#x60;insert_window_in_tx&#x60;. |
| [**deleteMaintenanceWindow**](CrateApiMaintenanceApi.md#deletemaintenancewindow) | **DELETE** /api/v1/maintenance-windows/{window_id} | Delete a maintenance window. The org-owned row resolves first (404), then session-authenticated callers get 410 — no transaction, delete, or audit row follows on the 410 path. API-key callers (Terraform) delete normally; the copilot bypasses via &#x60;delete_window_in_tx&#x60;. |
| [**listMaintenanceNotices**](CrateApiMaintenanceApi.md#listmaintenancenotices) | **GET** /api/v1/maintenance-windows/notices |  |
| [**listMaintenanceWindows**](CrateApiMaintenanceApi.md#listmaintenancewindows) | **GET** /api/v1/maintenance-windows |  |
| [**maintenanceCalendar**](CrateApiMaintenanceApi.md#maintenancecalendar) | **GET** /api/v1/maintenance-windows/calendar |  |
| [**patchMaintenanceWindow**](CrateApiMaintenanceApi.md#patchmaintenancewindow) | **PATCH** /api/v1/maintenance-windows/{window_id} | Patch a maintenance window. The org-owned row resolves first (404), then session-authenticated callers get 410 — no body parsing, update, or audit row follows on the 410 path. API-key callers (Terraform) patch normally; the copilot bypasses via &#x60;patch_window_in_tx&#x60;. |
| [**previewMaintenanceOccurrences**](CrateApiMaintenanceApi.md#previewmaintenanceoccurrences) | **GET** /api/v1/maintenance-windows/{window_id}/occurrences |  |



## createMaintenanceWindow

> MaintenanceWindowRead createMaintenanceWindow(body)

Create a maintenance window. Session-authenticated callers get 410 before any body parsing or insert; API-key callers (Terraform) create normally. The copilot bypasses this gate via &#x60;insert_window_in_tx&#x60;.

### Example

```ts
import {
  Configuration,
  CrateApiMaintenanceApi,
} from '@pulsegrid/sdk';
import type { CreateMaintenanceWindowRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: ApiKeyHeader
    apiKey: "YOUR API KEY",
    // Configure HTTP bearer authorization: bearer_auth
    accessToken: "YOUR BEARER TOKEN",
  });
  const api = new CrateApiMaintenanceApi(config);

  const body = {
    // any
    body: ...,
  } satisfies CreateMaintenanceWindowRequest;

  try {
    const data = await api.createMaintenanceWindow(body);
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
| **body** | `any` |  | |

### Return type

[**MaintenanceWindowRead**](MaintenanceWindowRead.md)

### Authorization

[ApiKeyHeader](../README.md#ApiKeyHeader), [bearer_auth](../README.md#bearer_auth)

### HTTP request headers

- **Content-Type**: `application/json`
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **201** | Created (API-key callers only) |  -  |
| **401** | Unauthenticated |  -  |
| **403** | Requires a writer role |  -  |
| **410** | Manual maintenance-window creation is deprecated for session callers; use the AI copilot |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## deleteMaintenanceWindow

> deleteMaintenanceWindow(windowId)

Delete a maintenance window. The org-owned row resolves first (404), then session-authenticated callers get 410 — no transaction, delete, or audit row follows on the 410 path. API-key callers (Terraform) delete normally; the copilot bypasses via &#x60;delete_window_in_tx&#x60;.

### Example

```ts
import {
  Configuration,
  CrateApiMaintenanceApi,
} from '@pulsegrid/sdk';
import type { DeleteMaintenanceWindowRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: ApiKeyHeader
    apiKey: "YOUR API KEY",
    // Configure HTTP bearer authorization: bearer_auth
    accessToken: "YOUR BEARER TOKEN",
  });
  const api = new CrateApiMaintenanceApi(config);

  const body = {
    // number
    windowId: 56,
  } satisfies DeleteMaintenanceWindowRequest;

  try {
    const data = await api.deleteMaintenanceWindow(body);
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
| **windowId** | `number` |  | [Defaults to `undefined`] |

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
| **204** | Deleted (API-key callers only) |  -  |
| **401** | Unauthenticated |  -  |
| **403** | Requires a writer role |  -  |
| **404** | Resource not found |  -  |
| **410** | Manual maintenance-window deletion is deprecated for session callers; use the AI copilot |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## listMaintenanceNotices

> Array&lt;MaintenanceNoticeRead&gt; listMaintenanceNotices()



### Example

```ts
import {
  Configuration,
  CrateApiMaintenanceApi,
} from '@pulsegrid/sdk';
import type { ListMaintenanceNoticesRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: ApiKeyHeader
    apiKey: "YOUR API KEY",
    // Configure HTTP bearer authorization: bearer_auth
    accessToken: "YOUR BEARER TOKEN",
  });
  const api = new CrateApiMaintenanceApi(config);

  try {
    const data = await api.listMaintenanceNotices();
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

[**Array&lt;MaintenanceNoticeRead&gt;**](MaintenanceNoticeRead.md)

### Authorization

[ApiKeyHeader](../README.md#ApiKeyHeader), [bearer_auth](../README.md#bearer_auth)

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Planned maintenance notices |  -  |
| **401** | Unauthenticated |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## listMaintenanceWindows

> Array&lt;MaintenanceWindowRead&gt; listMaintenanceWindows()



### Example

```ts
import {
  Configuration,
  CrateApiMaintenanceApi,
} from '@pulsegrid/sdk';
import type { ListMaintenanceWindowsRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: ApiKeyHeader
    apiKey: "YOUR API KEY",
    // Configure HTTP bearer authorization: bearer_auth
    accessToken: "YOUR BEARER TOKEN",
  });
  const api = new CrateApiMaintenanceApi(config);

  try {
    const data = await api.listMaintenanceWindows();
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

[**Array&lt;MaintenanceWindowRead&gt;**](MaintenanceWindowRead.md)

### Authorization

[ApiKeyHeader](../README.md#ApiKeyHeader), [bearer_auth](../README.md#bearer_auth)

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Maintenance windows |  -  |
| **401** | Unauthenticated |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## maintenanceCalendar

> Array&lt;MaintenanceCalendarEvent&gt; maintenanceCalendar()



### Example

```ts
import {
  Configuration,
  CrateApiMaintenanceApi,
} from '@pulsegrid/sdk';
import type { MaintenanceCalendarRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: ApiKeyHeader
    apiKey: "YOUR API KEY",
    // Configure HTTP bearer authorization: bearer_auth
    accessToken: "YOUR BEARER TOKEN",
  });
  const api = new CrateApiMaintenanceApi(config);

  try {
    const data = await api.maintenanceCalendar();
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

[**Array&lt;MaintenanceCalendarEvent&gt;**](MaintenanceCalendarEvent.md)

### Authorization

[ApiKeyHeader](../README.md#ApiKeyHeader), [bearer_auth](../README.md#bearer_auth)

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Calendar events |  -  |
| **401** | Unauthenticated |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## patchMaintenanceWindow

> MaintenanceWindowRead patchMaintenanceWindow(windowId, body)

Patch a maintenance window. The org-owned row resolves first (404), then session-authenticated callers get 410 — no body parsing, update, or audit row follows on the 410 path. API-key callers (Terraform) patch normally; the copilot bypasses via &#x60;patch_window_in_tx&#x60;.

### Example

```ts
import {
  Configuration,
  CrateApiMaintenanceApi,
} from '@pulsegrid/sdk';
import type { PatchMaintenanceWindowRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: ApiKeyHeader
    apiKey: "YOUR API KEY",
    // Configure HTTP bearer authorization: bearer_auth
    accessToken: "YOUR BEARER TOKEN",
  });
  const api = new CrateApiMaintenanceApi(config);

  const body = {
    // number
    windowId: 56,
    // any
    body: ...,
  } satisfies PatchMaintenanceWindowRequest;

  try {
    const data = await api.patchMaintenanceWindow(body);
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
| **windowId** | `number` |  | [Defaults to `undefined`] |
| **body** | `any` |  | |

### Return type

[**MaintenanceWindowRead**](MaintenanceWindowRead.md)

### Authorization

[ApiKeyHeader](../README.md#ApiKeyHeader), [bearer_auth](../README.md#bearer_auth)

### HTTP request headers

- **Content-Type**: `application/json`
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Updated (API-key callers only) |  -  |
| **401** | Unauthenticated |  -  |
| **403** | Requires a writer role |  -  |
| **404** | Resource not found |  -  |
| **410** | Manual maintenance-window edits are deprecated for session callers; use the AI copilot |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## previewMaintenanceOccurrences

> Array&lt;MaintenanceOccurrencePreview&gt; previewMaintenanceOccurrences(windowId)



### Example

```ts
import {
  Configuration,
  CrateApiMaintenanceApi,
} from '@pulsegrid/sdk';
import type { PreviewMaintenanceOccurrencesRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: ApiKeyHeader
    apiKey: "YOUR API KEY",
    // Configure HTTP bearer authorization: bearer_auth
    accessToken: "YOUR BEARER TOKEN",
  });
  const api = new CrateApiMaintenanceApi(config);

  const body = {
    // number
    windowId: 56,
  } satisfies PreviewMaintenanceOccurrencesRequest;

  try {
    const data = await api.previewMaintenanceOccurrences(body);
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
| **windowId** | `number` |  | [Defaults to `undefined`] |

### Return type

[**Array&lt;MaintenanceOccurrencePreview&gt;**](MaintenanceOccurrencePreview.md)

### Authorization

[ApiKeyHeader](../README.md#ApiKeyHeader), [bearer_auth](../README.md#bearer_auth)

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Occurrence preview |  -  |
| **401** | Unauthenticated |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)

