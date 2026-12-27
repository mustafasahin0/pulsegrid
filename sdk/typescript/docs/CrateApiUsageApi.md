# CrateApiUsageApi

All URIs are relative to *http://localhost*

| Method | HTTP request | Description |
|------------- | ------------- | -------------|
| [**getUsageSummary**](CrateApiUsageApi.md#getusagesummary) | **GET** /api/v1/usage/summary |  |
| [**updateQuotas**](CrateApiUsageApi.md#updatequotas) | **PATCH** /api/v1/usage/quotas |  |



## getUsageSummary

> UsageSummary getUsageSummary()



### Example

```ts
import {
  Configuration,
  CrateApiUsageApi,
} from '@pulsegrid/sdk';
import type { GetUsageSummaryRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: ApiKeyHeader
    apiKey: "YOUR API KEY",
    // Configure HTTP bearer authorization: bearer_auth
    accessToken: "YOUR BEARER TOKEN",
  });
  const api = new CrateApiUsageApi(config);

  try {
    const data = await api.getUsageSummary();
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

[ApiKeyHeader](../README.md#ApiKeyHeader), [bearer_auth](../README.md#bearer_auth)

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Usage summary |  -  |
| **401** | Unauthorized |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## updateQuotas

> OrgQuotaRead updateQuotas(body)



### Example

```ts
import {
  Configuration,
  CrateApiUsageApi,
} from '@pulsegrid/sdk';
import type { UpdateQuotasRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: ApiKeyHeader
    apiKey: "YOUR API KEY",
    // Configure HTTP bearer authorization: bearer_auth
    accessToken: "YOUR BEARER TOKEN",
  });
  const api = new CrateApiUsageApi(config);

  const body = {
    // any | OrgQuotaPatchRequest
    body: ...,
  } satisfies UpdateQuotasRequest;

  try {
    const data = await api.updateQuotas(body);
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
| **body** | `any` | OrgQuotaPatchRequest | |

### Return type

[**OrgQuotaRead**](OrgQuotaRead.md)

### Authorization

[ApiKeyHeader](../README.md#ApiKeyHeader), [bearer_auth](../README.md#bearer_auth)

### HTTP request headers

- **Content-Type**: `application/json`
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Updated quotas |  -  |
| **403** | Requires role: owner, admin |  -  |
| **422** | Validation error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)

