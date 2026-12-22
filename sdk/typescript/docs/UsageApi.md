# UsageApi

All URIs are relative to *http://localhost*

| Method | HTTP request | Description |
|------------- | ------------- | -------------|
| [**getUsageSummaryApiV1UsageSummaryGet**](UsageApi.md#getusagesummaryapiv1usagesummaryget) | **GET** /api/v1/usage/summary | Get Usage Summary |
| [**updateQuotasApiV1UsageQuotasPatch**](UsageApi.md#updatequotasapiv1usagequotaspatch) | **PATCH** /api/v1/usage/quotas | Update Quotas |



## getUsageSummaryApiV1UsageSummaryGet

> UsageSummary getUsageSummaryApiV1UsageSummaryGet()

Get Usage Summary

Plan tier + every metered resource\&#39;s live count vs. its limit.

### Example

```ts
import {
  Configuration,
  UsageApi,
} from '@pulsegrid/sdk';
import type { GetUsageSummaryApiV1UsageSummaryGetRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new UsageApi(config);

  try {
    const data = await api.getUsageSummaryApiV1UsageSummaryGet();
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

[**UsageSummary**](UsageSummary.md)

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


## updateQuotasApiV1UsageQuotasPatch

> OrgQuotaRead updateQuotasApiV1UsageQuotasPatch(orgQuotaPatchRequest)

Update Quotas

Adjust the org\&#39;s informational metering limits (owner/admin).  Issue #93 / #61: &#x60;&#x60;plan_tier&#x60;&#x60; and &#x60;&#x60;max_monitors&#x60;&#x60; are billing-owned and rejected by the request schema (422) — the enforced monitor limit lives on the Organization row and is not tenant-writable here.

### Example

```ts
import {
  Configuration,
  UsageApi,
} from '@pulsegrid/sdk';
import type { UpdateQuotasApiV1UsageQuotasPatchRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new UsageApi(config);

  const body = {
    // OrgQuotaPatchRequest
    orgQuotaPatchRequest: ...,
  } satisfies UpdateQuotasApiV1UsageQuotasPatchRequest;

  try {
    const data = await api.updateQuotasApiV1UsageQuotasPatch(body);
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
| **orgQuotaPatchRequest** | [OrgQuotaPatchRequest](OrgQuotaPatchRequest.md) |  | |

### Return type

[**OrgQuotaRead**](OrgQuotaRead.md)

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

