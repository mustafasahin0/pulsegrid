# ReportsApi

All URIs are relative to *http://localhost*

| Method | HTTP request | Description |
|------------- | ------------- | -------------|
| [**exportSlaReportApiV1ReportsSlaGet**](ReportsApi.md#exportslareportapiv1reportsslaget) | **GET** /api/v1/reports/sla | Export Sla Report |



## exportSlaReportApiV1ReportsSlaGet

> any exportSlaReportApiV1ReportsSlaGet(days, format)

Export Sla Report

### Example

```ts
import {
  Configuration,
  ReportsApi,
} from '@pulsegrid/sdk';
import type { ExportSlaReportApiV1ReportsSlaGetRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new ReportsApi(config);

  const body = {
    // number (optional)
    days: 56,
    // string (optional)
    format: format_example,
  } satisfies ExportSlaReportApiV1ReportsSlaGetRequest;

  try {
    const data = await api.exportSlaReportApiV1ReportsSlaGet(body);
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
| **days** | `number` |  | [Optional] [Defaults to `30`] |
| **format** | `string` |  | [Optional] [Defaults to `&#39;csv&#39;`] |

### Return type

**any**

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

