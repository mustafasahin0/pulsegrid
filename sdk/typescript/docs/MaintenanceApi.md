# MaintenanceApi

All URIs are relative to *http://localhost*

| Method | HTTP request | Description |
|------------- | ------------- | -------------|
| [**createMaintenanceWindowApiV1MaintenanceWindowsPost**](MaintenanceApi.md#createmaintenancewindowapiv1maintenancewindowspost) | **POST** /api/v1/maintenance-windows | Create Maintenance Window |
| [**deleteMaintenanceWindowApiV1MaintenanceWindowsWindowIdDelete**](MaintenanceApi.md#deletemaintenancewindowapiv1maintenancewindowswindowiddelete) | **DELETE** /api/v1/maintenance-windows/{window_id} | Delete Maintenance Window |
| [**listMaintenanceNoticesApiV1MaintenanceWindowsNoticesGet**](MaintenanceApi.md#listmaintenancenoticesapiv1maintenancewindowsnoticesget) | **GET** /api/v1/maintenance-windows/notices | List Maintenance Notices |
| [**listMaintenanceWindowsApiV1MaintenanceWindowsGet**](MaintenanceApi.md#listmaintenancewindowsapiv1maintenancewindowsget) | **GET** /api/v1/maintenance-windows | List Maintenance Windows |
| [**maintenanceCalendarApiV1MaintenanceWindowsCalendarGet**](MaintenanceApi.md#maintenancecalendarapiv1maintenancewindowscalendarget) | **GET** /api/v1/maintenance-windows/calendar | Maintenance Calendar |
| [**patchMaintenanceWindowApiV1MaintenanceWindowsWindowIdPatch**](MaintenanceApi.md#patchmaintenancewindowapiv1maintenancewindowswindowidpatch) | **PATCH** /api/v1/maintenance-windows/{window_id} | Patch Maintenance Window |
| [**previewMaintenanceOccurrencesApiV1MaintenanceWindowsWindowIdOccurrencesGet**](MaintenanceApi.md#previewmaintenanceoccurrencesapiv1maintenancewindowswindowidoccurrencesget) | **GET** /api/v1/maintenance-windows/{window_id}/occurrences | Preview Maintenance Occurrences |



## createMaintenanceWindowApiV1MaintenanceWindowsPost

> MaintenanceWindowRead createMaintenanceWindowApiV1MaintenanceWindowsPost(maintenanceWindowCreateRequest)

Create Maintenance Window

### Example

```ts
import {
  Configuration,
  MaintenanceApi,
} from '@pulsegrid/sdk';
import type { CreateMaintenanceWindowApiV1MaintenanceWindowsPostRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new MaintenanceApi(config);

  const body = {
    // MaintenanceWindowCreateRequest
    maintenanceWindowCreateRequest: ...,
  } satisfies CreateMaintenanceWindowApiV1MaintenanceWindowsPostRequest;

  try {
    const data = await api.createMaintenanceWindowApiV1MaintenanceWindowsPost(body);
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
| **maintenanceWindowCreateRequest** | [MaintenanceWindowCreateRequest](MaintenanceWindowCreateRequest.md) |  | |

### Return type

[**MaintenanceWindowRead**](MaintenanceWindowRead.md)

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


## deleteMaintenanceWindowApiV1MaintenanceWindowsWindowIdDelete

> deleteMaintenanceWindowApiV1MaintenanceWindowsWindowIdDelete(windowId)

Delete Maintenance Window

### Example

```ts
import {
  Configuration,
  MaintenanceApi,
} from '@pulsegrid/sdk';
import type { DeleteMaintenanceWindowApiV1MaintenanceWindowsWindowIdDeleteRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new MaintenanceApi(config);

  const body = {
    // number
    windowId: 56,
  } satisfies DeleteMaintenanceWindowApiV1MaintenanceWindowsWindowIdDeleteRequest;

  try {
    const data = await api.deleteMaintenanceWindowApiV1MaintenanceWindowsWindowIdDelete(body);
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


## listMaintenanceNoticesApiV1MaintenanceWindowsNoticesGet

> Array&lt;MaintenanceNoticeRead&gt; listMaintenanceNoticesApiV1MaintenanceWindowsNoticesGet(windowId, status, limit)

List Maintenance Notices

Planned maintenance notices for the org, newest first (V13.2).

### Example

```ts
import {
  Configuration,
  MaintenanceApi,
} from '@pulsegrid/sdk';
import type { ListMaintenanceNoticesApiV1MaintenanceWindowsNoticesGetRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new MaintenanceApi(config);

  const body = {
    // number | Filter by window (optional)
    windowId: 56,
    // string | Filter by delivery status (pending|sent|failed|skipped) (optional)
    status: status_example,
    // number (optional)
    limit: 56,
  } satisfies ListMaintenanceNoticesApiV1MaintenanceWindowsNoticesGetRequest;

  try {
    const data = await api.listMaintenanceNoticesApiV1MaintenanceWindowsNoticesGet(body);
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
| **windowId** | `number` | Filter by window | [Optional] [Defaults to `undefined`] |
| **status** | `string` | Filter by delivery status (pending|sent|failed|skipped) | [Optional] [Defaults to `undefined`] |
| **limit** | `number` |  | [Optional] [Defaults to `50`] |

### Return type

[**Array&lt;MaintenanceNoticeRead&gt;**](MaintenanceNoticeRead.md)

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


## listMaintenanceWindowsApiV1MaintenanceWindowsGet

> Array&lt;MaintenanceWindowRead&gt; listMaintenanceWindowsApiV1MaintenanceWindowsGet(includeOccurrences)

List Maintenance Windows

### Example

```ts
import {
  Configuration,
  MaintenanceApi,
} from '@pulsegrid/sdk';
import type { ListMaintenanceWindowsApiV1MaintenanceWindowsGetRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new MaintenanceApi(config);

  const body = {
    // boolean | Include materialized occurrences of recurring templates (optional)
    includeOccurrences: true,
  } satisfies ListMaintenanceWindowsApiV1MaintenanceWindowsGetRequest;

  try {
    const data = await api.listMaintenanceWindowsApiV1MaintenanceWindowsGet(body);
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
| **includeOccurrences** | `boolean` | Include materialized occurrences of recurring templates | [Optional] [Defaults to `false`] |

### Return type

[**Array&lt;MaintenanceWindowRead&gt;**](MaintenanceWindowRead.md)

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


## maintenanceCalendarApiV1MaintenanceWindowsCalendarGet

> Array&lt;MaintenanceCalendarEvent&gt; maintenanceCalendarApiV1MaintenanceWindowsCalendarGet(start, end)

Maintenance Calendar

Every maintenance occurrence overlapping &#x60;&#x60;start..end&#x60;&#x60; (V13.3).  One-off windows contribute a single event; recurring templates contribute their materialized occurrences *plus* a virtual expansion of the rule, so the calendar is correct even before the worker has materialized the series. Events are deduped by start time, enriched with the monitor name, and sorted chronologically.

### Example

```ts
import {
  Configuration,
  MaintenanceApi,
} from '@pulsegrid/sdk';
import type { MaintenanceCalendarApiV1MaintenanceWindowsCalendarGetRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new MaintenanceApi(config);

  const body = {
    // Date | Range start (defaults to the first of the current month) (optional)
    start: 2013-10-20T19:20:30+01:00,
    // Date | Range end (defaults to the first of the next month) (optional)
    end: 2013-10-20T19:20:30+01:00,
  } satisfies MaintenanceCalendarApiV1MaintenanceWindowsCalendarGetRequest;

  try {
    const data = await api.maintenanceCalendarApiV1MaintenanceWindowsCalendarGet(body);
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
| **start** | `Date` | Range start (defaults to the first of the current month) | [Optional] [Defaults to `undefined`] |
| **end** | `Date` | Range end (defaults to the first of the next month) | [Optional] [Defaults to `undefined`] |

### Return type

[**Array&lt;MaintenanceCalendarEvent&gt;**](MaintenanceCalendarEvent.md)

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


## patchMaintenanceWindowApiV1MaintenanceWindowsWindowIdPatch

> MaintenanceWindowRead patchMaintenanceWindowApiV1MaintenanceWindowsWindowIdPatch(windowId, maintenanceWindowPatchRequest)

Patch Maintenance Window

### Example

```ts
import {
  Configuration,
  MaintenanceApi,
} from '@pulsegrid/sdk';
import type { PatchMaintenanceWindowApiV1MaintenanceWindowsWindowIdPatchRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new MaintenanceApi(config);

  const body = {
    // number
    windowId: 56,
    // MaintenanceWindowPatchRequest
    maintenanceWindowPatchRequest: ...,
  } satisfies PatchMaintenanceWindowApiV1MaintenanceWindowsWindowIdPatchRequest;

  try {
    const data = await api.patchMaintenanceWindowApiV1MaintenanceWindowsWindowIdPatch(body);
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
| **maintenanceWindowPatchRequest** | [MaintenanceWindowPatchRequest](MaintenanceWindowPatchRequest.md) |  | |

### Return type

[**MaintenanceWindowRead**](MaintenanceWindowRead.md)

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


## previewMaintenanceOccurrencesApiV1MaintenanceWindowsWindowIdOccurrencesGet

> Array&lt;MaintenanceOccurrencePreview&gt; previewMaintenanceOccurrencesApiV1MaintenanceWindowsWindowIdOccurrencesGet(windowId, until, limit)

Preview Maintenance Occurrences

### Example

```ts
import {
  Configuration,
  MaintenanceApi,
} from '@pulsegrid/sdk';
import type { PreviewMaintenanceOccurrencesApiV1MaintenanceWindowsWindowIdOccurrencesGetRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new MaintenanceApi(config);

  const body = {
    // number
    windowId: 56,
    // Date | Only return occurrences starting at or before this time (at most 365 days ahead) (optional)
    until: 2013-10-20T19:20:30+01:00,
    // number (optional)
    limit: 56,
  } satisfies PreviewMaintenanceOccurrencesApiV1MaintenanceWindowsWindowIdOccurrencesGetRequest;

  try {
    const data = await api.previewMaintenanceOccurrencesApiV1MaintenanceWindowsWindowIdOccurrencesGet(body);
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
| **until** | `Date` | Only return occurrences starting at or before this time (at most 365 days ahead) | [Optional] [Defaults to `undefined`] |
| **limit** | `number` |  | [Optional] [Defaults to `50`] |

### Return type

[**Array&lt;MaintenanceOccurrencePreview&gt;**](MaintenanceOccurrencePreview.md)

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

