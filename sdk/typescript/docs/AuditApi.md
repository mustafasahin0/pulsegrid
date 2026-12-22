# AuditApi

All URIs are relative to *http://localhost*

| Method | HTTP request | Description |
|------------- | ------------- | -------------|
| [**listAuditLogsApiV1AuditLogsGet**](AuditApi.md#listauditlogsapiv1auditlogsget) | **GET** /api/v1/audit-logs | List Audit Logs |



## listAuditLogsApiV1AuditLogsGet

> AuditLogListResponse listAuditLogsApiV1AuditLogsGet(limit, offset, action, resourceType)

List Audit Logs

Paginated audit trail for the caller\&#39;s org (owner/admin only).

### Example

```ts
import {
  Configuration,
  AuditApi,
} from '@pulsegrid/sdk';
import type { ListAuditLogsApiV1AuditLogsGetRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new AuditApi(config);

  const body = {
    // number (optional)
    limit: 56,
    // number (optional)
    offset: 56,
    // string (optional)
    action: action_example,
    // string (optional)
    resourceType: resourceType_example,
  } satisfies ListAuditLogsApiV1AuditLogsGetRequest;

  try {
    const data = await api.listAuditLogsApiV1AuditLogsGet(body);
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
| **limit** | `number` |  | [Optional] [Defaults to `50`] |
| **offset** | `number` |  | [Optional] [Defaults to `0`] |
| **action** | `string` |  | [Optional] [Defaults to `undefined`] |
| **resourceType** | `string` |  | [Optional] [Defaults to `undefined`] |

### Return type

[**AuditLogListResponse**](AuditLogListResponse.md)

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

