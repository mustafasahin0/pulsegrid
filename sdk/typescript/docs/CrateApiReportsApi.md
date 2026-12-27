# CrateApiReportsApi

All URIs are relative to *http://localhost*

| Method | HTTP request | Description |
|------------- | ------------- | -------------|
| [**exportSlaReport**](CrateApiReportsApi.md#exportslareport) | **GET** /api/v1/reports/sla |  |



## exportSlaReport

> exportSlaReport(days, format)



### Example

```ts
import {
  Configuration,
  CrateApiReportsApi,
} from '@pulsegrid/sdk';
import type { ExportSlaReportRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: ApiKeyHeader
    apiKey: "YOUR API KEY",
    // Configure HTTP bearer authorization: bearer_auth
    accessToken: "YOUR BEARER TOKEN",
  });
  const api = new CrateApiReportsApi(config);

  const body = {
    // number | Window in days (1-365, default 30) (optional)
    days: 789,
    // string | csv or json (default csv) (optional)
    format: format_example,
  } satisfies ExportSlaReportRequest;

  try {
    const data = await api.exportSlaReport(body);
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
| **days** | `number` | Window in days (1-365, default 30) | [Optional] [Defaults to `undefined`] |
| **format** | `string` | csv or json (default csv) | [Optional] [Defaults to `undefined`] |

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
| **200** | SLA report (JSON body or CSV attachment) |  -  |
| **401** | Unauthorized |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)

