# CrateApiScheduledReportsApi

All URIs are relative to *http://localhost*

| Method | HTTP request | Description |
|------------- | ------------- | -------------|
| [**createScheduledReport**](CrateApiScheduledReportsApi.md#createscheduledreport) | **POST** /api/v1/scheduled-reports |  |
| [**deleteScheduledReport**](CrateApiScheduledReportsApi.md#deletescheduledreport) | **DELETE** /api/v1/scheduled-reports/{report_id} |  |
| [**getScheduledReport**](CrateApiScheduledReportsApi.md#getscheduledreport) | **GET** /api/v1/scheduled-reports/{report_id} |  |
| [**listReportRuns**](CrateApiScheduledReportsApi.md#listreportruns) | **GET** /api/v1/scheduled-reports/{report_id}/runs |  |
| [**listScheduledReports**](CrateApiScheduledReportsApi.md#listscheduledreports) | **GET** /api/v1/scheduled-reports |  |
| [**patchScheduledReport**](CrateApiScheduledReportsApi.md#patchscheduledreport) | **PATCH** /api/v1/scheduled-reports/{report_id} |  |
| [**runScheduledReport**](CrateApiScheduledReportsApi.md#runscheduledreport) | **POST** /api/v1/scheduled-reports/{report_id}/run |  |



## createScheduledReport

> ScheduledReportRead createScheduledReport(body)



### Example

```ts
import {
  Configuration,
  CrateApiScheduledReportsApi,
} from '@pulsegrid/sdk';
import type { CreateScheduledReportRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: ApiKeyHeader
    apiKey: "YOUR API KEY",
    // Configure HTTP bearer authorization: bearer_auth
    accessToken: "YOUR BEARER TOKEN",
  });
  const api = new CrateApiScheduledReportsApi(config);

  const body = {
    // any | ScheduledReportCreateRequest
    body: ...,
  } satisfies CreateScheduledReportRequest;

  try {
    const data = await api.createScheduledReport(body);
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
| **body** | `any` | ScheduledReportCreateRequest | |

### Return type

[**ScheduledReportRead**](ScheduledReportRead.md)

### Authorization

[ApiKeyHeader](../README.md#ApiKeyHeader), [bearer_auth](../README.md#bearer_auth)

### HTTP request headers

- **Content-Type**: `application/json`
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **201** | Created |  -  |
| **403** | Requires role: owner, admin |  -  |
| **410** | Scheduled reports are deprecated and read-only; use AI briefings |  -  |
| **422** | Validation error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## deleteScheduledReport

> deleteScheduledReport(reportId)



### Example

```ts
import {
  Configuration,
  CrateApiScheduledReportsApi,
} from '@pulsegrid/sdk';
import type { DeleteScheduledReportRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: ApiKeyHeader
    apiKey: "YOUR API KEY",
    // Configure HTTP bearer authorization: bearer_auth
    accessToken: "YOUR BEARER TOKEN",
  });
  const api = new CrateApiScheduledReportsApi(config);

  const body = {
    // number | Scheduled report id
    reportId: 56,
  } satisfies DeleteScheduledReportRequest;

  try {
    const data = await api.deleteScheduledReport(body);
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
| **reportId** | `number` | Scheduled report id | [Defaults to `undefined`] |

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
| **204** | Deleted |  -  |
| **403** | Requires role: owner, admin |  -  |
| **404** | Scheduled report not found |  -  |
| **410** | Scheduled reports are deprecated and read-only; use AI briefings |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## getScheduledReport

> ScheduledReportRead getScheduledReport(reportId)



### Example

```ts
import {
  Configuration,
  CrateApiScheduledReportsApi,
} from '@pulsegrid/sdk';
import type { GetScheduledReportRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: ApiKeyHeader
    apiKey: "YOUR API KEY",
    // Configure HTTP bearer authorization: bearer_auth
    accessToken: "YOUR BEARER TOKEN",
  });
  const api = new CrateApiScheduledReportsApi(config);

  const body = {
    // number | Scheduled report id
    reportId: 56,
  } satisfies GetScheduledReportRequest;

  try {
    const data = await api.getScheduledReport(body);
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
| **reportId** | `number` | Scheduled report id | [Defaults to `undefined`] |

### Return type

[**ScheduledReportRead**](ScheduledReportRead.md)

### Authorization

[ApiKeyHeader](../README.md#ApiKeyHeader), [bearer_auth](../README.md#bearer_auth)

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Scheduled report |  -  |
| **404** | Scheduled report not found |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## listReportRuns

> Array&lt;ReportRunRead&gt; listReportRuns(reportId, limit, offset)



### Example

```ts
import {
  Configuration,
  CrateApiScheduledReportsApi,
} from '@pulsegrid/sdk';
import type { ListReportRunsRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: ApiKeyHeader
    apiKey: "YOUR API KEY",
    // Configure HTTP bearer authorization: bearer_auth
    accessToken: "YOUR BEARER TOKEN",
  });
  const api = new CrateApiScheduledReportsApi(config);

  const body = {
    // number | Scheduled report id
    reportId: 56,
    // number | Page size (1-200, default 50) (optional)
    limit: 789,
    // number | Row offset (default 0) (optional)
    offset: 789,
  } satisfies ListReportRunsRequest;

  try {
    const data = await api.listReportRuns(body);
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
| **reportId** | `number` | Scheduled report id | [Defaults to `undefined`] |
| **limit** | `number` | Page size (1-200, default 50) | [Optional] [Defaults to `undefined`] |
| **offset** | `number` | Row offset (default 0) | [Optional] [Defaults to `undefined`] |

### Return type

[**Array&lt;ReportRunRead&gt;**](ReportRunRead.md)

### Authorization

[ApiKeyHeader](../README.md#ApiKeyHeader), [bearer_auth](../README.md#bearer_auth)

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Report runs, newest first |  -  |
| **404** | Scheduled report not found |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## listScheduledReports

> Array&lt;ScheduledReportRead&gt; listScheduledReports()



### Example

```ts
import {
  Configuration,
  CrateApiScheduledReportsApi,
} from '@pulsegrid/sdk';
import type { ListScheduledReportsRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: ApiKeyHeader
    apiKey: "YOUR API KEY",
    // Configure HTTP bearer authorization: bearer_auth
    accessToken: "YOUR BEARER TOKEN",
  });
  const api = new CrateApiScheduledReportsApi(config);

  try {
    const data = await api.listScheduledReports();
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

[ApiKeyHeader](../README.md#ApiKeyHeader), [bearer_auth](../README.md#bearer_auth)

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Scheduled reports |  -  |
| **401** | Unauthorized |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## patchScheduledReport

> ScheduledReportRead patchScheduledReport(reportId, body)



### Example

```ts
import {
  Configuration,
  CrateApiScheduledReportsApi,
} from '@pulsegrid/sdk';
import type { PatchScheduledReportRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: ApiKeyHeader
    apiKey: "YOUR API KEY",
    // Configure HTTP bearer authorization: bearer_auth
    accessToken: "YOUR BEARER TOKEN",
  });
  const api = new CrateApiScheduledReportsApi(config);

  const body = {
    // number | Scheduled report id
    reportId: 56,
    // any | ScheduledReportPatchRequest
    body: ...,
  } satisfies PatchScheduledReportRequest;

  try {
    const data = await api.patchScheduledReport(body);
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
| **reportId** | `number` | Scheduled report id | [Defaults to `undefined`] |
| **body** | `any` | ScheduledReportPatchRequest | |

### Return type

[**ScheduledReportRead**](ScheduledReportRead.md)

### Authorization

[ApiKeyHeader](../README.md#ApiKeyHeader), [bearer_auth](../README.md#bearer_auth)

### HTTP request headers

- **Content-Type**: `application/json`
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Updated |  -  |
| **403** | Requires role: owner, admin |  -  |
| **404** | Scheduled report not found |  -  |
| **410** | Scheduled reports are deprecated and read-only; use AI briefings |  -  |
| **422** | Validation error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## runScheduledReport

> ReportRunRead runScheduledReport(reportId)



### Example

```ts
import {
  Configuration,
  CrateApiScheduledReportsApi,
} from '@pulsegrid/sdk';
import type { RunScheduledReportRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: ApiKeyHeader
    apiKey: "YOUR API KEY",
    // Configure HTTP bearer authorization: bearer_auth
    accessToken: "YOUR BEARER TOKEN",
  });
  const api = new CrateApiScheduledReportsApi(config);

  const body = {
    // number | Scheduled report id
    reportId: 56,
  } satisfies RunScheduledReportRequest;

  try {
    const data = await api.runScheduledReport(body);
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
| **reportId** | `number` | Scheduled report id | [Defaults to `undefined`] |

### Return type

[**ReportRunRead**](ReportRunRead.md)

### Authorization

[ApiKeyHeader](../README.md#ApiKeyHeader), [bearer_auth](../README.md#bearer_auth)

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Report run |  -  |
| **403** | Requires role: owner, admin |  -  |
| **404** | Scheduled report not found |  -  |
| **410** | Scheduled reports are deprecated and read-only; use AI briefings |  -  |
| **502** | Failed to deliver the report digest |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)

