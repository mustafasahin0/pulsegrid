# CrateApiAuditApi

All URIs are relative to *http://localhost*

| Method | HTTP request | Description |
|------------- | ------------- | -------------|
| [**listAuditLogs**](CrateApiAuditApi.md#listauditlogs) | **GET** /api/v1/audit-logs |  |



## listAuditLogs

> AuditLogListResponse listAuditLogs(limit, offset, action, resourceType)



### Example

```ts
import {
  Configuration,
  CrateApiAuditApi,
} from '@pulsegrid/sdk';
import type { ListAuditLogsRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: ApiKeyHeader
    apiKey: "YOUR API KEY",
    // Configure HTTP bearer authorization: bearer_auth
    accessToken: "YOUR BEARER TOKEN",
  });
  const api = new CrateApiAuditApi(config);

  const body = {
    // number | Page size (1-200, default 50) (optional)
    limit: 789,
    // number | Row offset (default 0) (optional)
    offset: 789,
    // string | Exact action filter (optional)
    action: action_example,
    // string | Exact resource_type filter (optional)
    resourceType: resourceType_example,
  } satisfies ListAuditLogsRequest;

  try {
    const data = await api.listAuditLogs(body);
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
| **limit** | `number` | Page size (1-200, default 50) | [Optional] [Defaults to `undefined`] |
| **offset** | `number` | Row offset (default 0) | [Optional] [Defaults to `undefined`] |
| **action** | `string` | Exact action filter | [Optional] [Defaults to `undefined`] |
| **resourceType** | `string` | Exact resource_type filter | [Optional] [Defaults to `undefined`] |

### Return type

[**AuditLogListResponse**](AuditLogListResponse.md)

### Authorization

[ApiKeyHeader](../README.md#ApiKeyHeader), [bearer_auth](../README.md#bearer_auth)

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Audit log page |  -  |
| **401** | Unauthorized |  -  |
| **403** | Requires role: owner, admin |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)

