# ScheduledReportsApi

All URIs are relative to *http://localhost*

| Method | HTTP request | Description |
|------------- | ------------- | -------------|
| [**createScheduledReportApiV1ScheduledReportsPost**](ScheduledReportsApi.md#createscheduledreportapiv1scheduledreportspost) | **POST** /api/v1/scheduled-reports | Create Scheduled Report |
| [**deleteScheduledReportApiV1ScheduledReportsReportIdDelete**](ScheduledReportsApi.md#deletescheduledreportapiv1scheduledreportsreportiddelete) | **DELETE** /api/v1/scheduled-reports/{report_id} | Delete Scheduled Report |
| [**getScheduledReportApiV1ScheduledReportsReportIdGet**](ScheduledReportsApi.md#getscheduledreportapiv1scheduledreportsreportidget) | **GET** /api/v1/scheduled-reports/{report_id} | Get Scheduled Report |
| [**listReportRunsApiV1ScheduledReportsReportIdRunsGet**](ScheduledReportsApi.md#listreportrunsapiv1scheduledreportsreportidrunsget) | **GET** /api/v1/scheduled-reports/{report_id}/runs | List Report Runs |
| [**listScheduledReportsApiV1ScheduledReportsGet**](ScheduledReportsApi.md#listscheduledreportsapiv1scheduledreportsget) | **GET** /api/v1/scheduled-reports | List Scheduled Reports |
| [**patchScheduledReportApiV1ScheduledReportsReportIdPatch**](ScheduledReportsApi.md#patchscheduledreportapiv1scheduledreportsreportidpatch) | **PATCH** /api/v1/scheduled-reports/{report_id} | Patch Scheduled Report |
| [**runScheduledReportApiV1ScheduledReportsReportIdRunPost**](ScheduledReportsApi.md#runscheduledreportapiv1scheduledreportsreportidrunpost) | **POST** /api/v1/scheduled-reports/{report_id}/run | Run Scheduled Report |



## createScheduledReportApiV1ScheduledReportsPost

> ScheduledReportRead createScheduledReportApiV1ScheduledReportsPost(scheduledReportCreateRequest)

Create Scheduled Report

### Example

```ts
import {
  Configuration,
  ScheduledReportsApi,
} from '@pulsegrid/sdk';
import type { CreateScheduledReportApiV1ScheduledReportsPostRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new ScheduledReportsApi(config);

  const body = {
    // ScheduledReportCreateRequest
    scheduledReportCreateRequest: ...,
  } satisfies CreateScheduledReportApiV1ScheduledReportsPostRequest;

  try {
    const data = await api.createScheduledReportApiV1ScheduledReportsPost(body);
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
| **scheduledReportCreateRequest** | [ScheduledReportCreateRequest](ScheduledReportCreateRequest.md) |  | |

### Return type

[**ScheduledReportRead**](ScheduledReportRead.md)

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


## deleteScheduledReportApiV1ScheduledReportsReportIdDelete

> deleteScheduledReportApiV1ScheduledReportsReportIdDelete(reportId)

Delete Scheduled Report

### Example

```ts
import {
  Configuration,
  ScheduledReportsApi,
} from '@pulsegrid/sdk';
import type { DeleteScheduledReportApiV1ScheduledReportsReportIdDeleteRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new ScheduledReportsApi(config);

  const body = {
    // number
    reportId: 56,
  } satisfies DeleteScheduledReportApiV1ScheduledReportsReportIdDeleteRequest;

  try {
    const data = await api.deleteScheduledReportApiV1ScheduledReportsReportIdDelete(body);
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
| **reportId** | `number` |  | [Defaults to `undefined`] |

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


## getScheduledReportApiV1ScheduledReportsReportIdGet

> ScheduledReportRead getScheduledReportApiV1ScheduledReportsReportIdGet(reportId)

Get Scheduled Report

### Example

```ts
import {
  Configuration,
  ScheduledReportsApi,
} from '@pulsegrid/sdk';
import type { GetScheduledReportApiV1ScheduledReportsReportIdGetRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new ScheduledReportsApi(config);

  const body = {
    // number
    reportId: 56,
  } satisfies GetScheduledReportApiV1ScheduledReportsReportIdGetRequest;

  try {
    const data = await api.getScheduledReportApiV1ScheduledReportsReportIdGet(body);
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
| **reportId** | `number` |  | [Defaults to `undefined`] |

### Return type

[**ScheduledReportRead**](ScheduledReportRead.md)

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


## listReportRunsApiV1ScheduledReportsReportIdRunsGet

> Array&lt;ReportRunRead&gt; listReportRunsApiV1ScheduledReportsReportIdRunsGet(reportId, limit, offset)

List Report Runs

Recent runs for *report_id*, newest first (drives the history drawer).  Issue #217: &#x60;&#x60;limit&#x60;&#x60; / &#x60;&#x60;offset&#x60;&#x60; bound the page. &#x60;&#x60;ReportRun&#x60;&#x60; rows are appended one per manual run and nothing in &#x60;&#x60;backend/app&#x60;&#x60; prunes them (only the parent\&#39;s &#x60;&#x60;ON DELETE CASCADE&#x60;&#x60; removes any), so the unbounded list made one GET cost the sum of the whole run history — and every row carries &#x60;&#x60;summary_json&#x60;&#x60;, the full rendered digest (per-monitor uptime stats, incident counts, summary JSON). The bounds mirror &#x60;&#x60;GET /audit-logs&#x60;&#x60; and #208\&#39;s config-snapshot list: same parameter names, same default 50 and maximum 200, and the same &#x60;&#x60;created_at&#x60;&#x60; desc + &#x60;&#x60;id&#x60;&#x60; desc ordering that &#x60;&#x60;offset&#x60;&#x60; pages through.  The default is 50 rather than the tighter 20/100 shape used by &#x60;&#x60;list_workflow_runs&#x60;&#x60; deliberately: the reports-page drawer has no pagination UI, so a small default would silently hide history users can see today. 50 keeps every realistic history intact on the first page.  &#x60;&#x60;summary_json&#x60;&#x60; deliberately stays on the row. The issue\&#39;s second suggestion (metadata-only list, digest served from a per-run fetch) is a response-schema change with a far wider blast radius than the defect requires, and #208 is the in-repo precedent for why it is unsafe: a credential-redaction test reads the payload field off the LIST endpoint. So this fix bounds the transfer and changes nothing about what a row contains — &#x60;&#x60;test_every_row_keeps_summary&#x60;&#x60; pins that.  The tenant predicate is untouched: &#x60;&#x60;_get_org_report&#x60;&#x60; still 404s a foreign &#x60;&#x60;report_id&#x60;&#x60; before any row is read.

### Example

```ts
import {
  Configuration,
  ScheduledReportsApi,
} from '@pulsegrid/sdk';
import type { ListReportRunsApiV1ScheduledReportsReportIdRunsGetRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new ScheduledReportsApi(config);

  const body = {
    // number
    reportId: 56,
    // number (optional)
    limit: 56,
    // number (optional)
    offset: 56,
  } satisfies ListReportRunsApiV1ScheduledReportsReportIdRunsGetRequest;

  try {
    const data = await api.listReportRunsApiV1ScheduledReportsReportIdRunsGet(body);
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
| **reportId** | `number` |  | [Defaults to `undefined`] |
| **limit** | `number` |  | [Optional] [Defaults to `50`] |
| **offset** | `number` |  | [Optional] [Defaults to `0`] |

### Return type

[**Array&lt;ReportRunRead&gt;**](ReportRunRead.md)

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


## listScheduledReportsApiV1ScheduledReportsGet

> Array&lt;ScheduledReportRead&gt; listScheduledReportsApiV1ScheduledReportsGet()

List Scheduled Reports

### Example

```ts
import {
  Configuration,
  ScheduledReportsApi,
} from '@pulsegrid/sdk';
import type { ListScheduledReportsApiV1ScheduledReportsGetRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new ScheduledReportsApi(config);

  try {
    const data = await api.listScheduledReportsApiV1ScheduledReportsGet();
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

[**Array&lt;ScheduledReportRead&gt;**](ScheduledReportRead.md)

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


## patchScheduledReportApiV1ScheduledReportsReportIdPatch

> ScheduledReportRead patchScheduledReportApiV1ScheduledReportsReportIdPatch(reportId, scheduledReportPatchRequest)

Patch Scheduled Report

### Example

```ts
import {
  Configuration,
  ScheduledReportsApi,
} from '@pulsegrid/sdk';
import type { PatchScheduledReportApiV1ScheduledReportsReportIdPatchRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new ScheduledReportsApi(config);

  const body = {
    // number
    reportId: 56,
    // ScheduledReportPatchRequest
    scheduledReportPatchRequest: ...,
  } satisfies PatchScheduledReportApiV1ScheduledReportsReportIdPatchRequest;

  try {
    const data = await api.patchScheduledReportApiV1ScheduledReportsReportIdPatch(body);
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
| **reportId** | `number` |  | [Defaults to `undefined`] |
| **scheduledReportPatchRequest** | [ScheduledReportPatchRequest](ScheduledReportPatchRequest.md) |  | |

### Return type

[**ScheduledReportRead**](ScheduledReportRead.md)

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


## runScheduledReportApiV1ScheduledReportsReportIdRunPost

> ReportRunRead runScheduledReportApiV1ScheduledReportsReportIdRunPost(reportId)

Run Scheduled Report

### Example

```ts
import {
  Configuration,
  ScheduledReportsApi,
} from '@pulsegrid/sdk';
import type { RunScheduledReportApiV1ScheduledReportsReportIdRunPostRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new ScheduledReportsApi(config);

  const body = {
    // number
    reportId: 56,
  } satisfies RunScheduledReportApiV1ScheduledReportsReportIdRunPostRequest;

  try {
    const data = await api.runScheduledReportApiV1ScheduledReportsReportIdRunPost(body);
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
| **reportId** | `number` |  | [Defaults to `undefined`] |

### Return type

[**ReportRunRead**](ReportRunRead.md)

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

