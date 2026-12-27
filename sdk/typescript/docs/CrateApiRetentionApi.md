# CrateApiRetentionApi

All URIs are relative to *http://localhost*

| Method | HTTP request | Description |
|------------- | ------------- | -------------|
| [**getRetentionSettings**](CrateApiRetentionApi.md#getretentionsettings) | **GET** /api/v1/retention/settings |  |
| [**patchRetentionSettings**](CrateApiRetentionApi.md#patchretentionsettings) | **PATCH** /api/v1/retention/settings |  |



## getRetentionSettings

> any getRetentionSettings()



### Example

```ts
import {
  Configuration,
  CrateApiRetentionApi,
} from '@pulsegrid/sdk';
import type { GetRetentionSettingsRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: ApiKeyHeader
    apiKey: "YOUR API KEY",
    // Configure HTTP bearer authorization: bearer_auth
    accessToken: "YOUR BEARER TOKEN",
  });
  const api = new CrateApiRetentionApi(config);

  try {
    const data = await api.getRetentionSettings();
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

**any**

### Authorization

[ApiKeyHeader](../README.md#ApiKeyHeader), [bearer_auth](../README.md#bearer_auth)

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Stored windows plus effective values |  -  |
| **401** | Unauthenticated |  -  |
| **404** | Organization not found |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## patchRetentionSettings

> any patchRetentionSettings(body)



### Example

```ts
import {
  Configuration,
  CrateApiRetentionApi,
} from '@pulsegrid/sdk';
import type { PatchRetentionSettingsRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: ApiKeyHeader
    apiKey: "YOUR API KEY",
    // Configure HTTP bearer authorization: bearer_auth
    accessToken: "YOUR BEARER TOKEN",
  });
  const api = new CrateApiRetentionApi(config);

  const body = {
    // any
    body: ...,
  } satisfies PatchRetentionSettingsRequest;

  try {
    const data = await api.patchRetentionSettings(body);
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

**any**

### Authorization

[ApiKeyHeader](../README.md#ApiKeyHeader), [bearer_auth](../README.md#bearer_auth)

### HTTP request headers

- **Content-Type**: `application/json`
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Updated retention settings |  -  |
| **401** | Unauthenticated |  -  |
| **403** | Requires a human owner/admin |  -  |
| **422** | Validation error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)

