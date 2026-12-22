# RetentionApi

All URIs are relative to *http://localhost*

| Method | HTTP request | Description |
|------------- | ------------- | -------------|
| [**getRetentionSettingsApiV1RetentionSettingsGet**](RetentionApi.md#getretentionsettingsapiv1retentionsettingsget) | **GET** /api/v1/retention/settings | Get Retention Settings |
| [**patchRetentionSettingsApiV1RetentionSettingsPatch**](RetentionApi.md#patchretentionsettingsapiv1retentionsettingspatch) | **PATCH** /api/v1/retention/settings | Patch Retention Settings |



## getRetentionSettingsApiV1RetentionSettingsGet

> OrgRetentionSettingsRead getRetentionSettingsApiV1RetentionSettingsGet()

Get Retention Settings

Stored windows plus effective (global-default-resolved) values.

### Example

```ts
import {
  Configuration,
  RetentionApi,
} from '@pulsegrid/sdk';
import type { GetRetentionSettingsApiV1RetentionSettingsGetRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new RetentionApi(config);

  try {
    const data = await api.getRetentionSettingsApiV1RetentionSettingsGet();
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

[**OrgRetentionSettingsRead**](OrgRetentionSettingsRead.md)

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


## patchRetentionSettingsApiV1RetentionSettingsPatch

> OrgRetentionSettingsRead patchRetentionSettingsApiV1RetentionSettingsPatch(orgRetentionSettingsPatchRequest)

Patch Retention Settings

Partial update; explicit null resets a window to inherit.

### Example

```ts
import {
  Configuration,
  RetentionApi,
} from '@pulsegrid/sdk';
import type { PatchRetentionSettingsApiV1RetentionSettingsPatchRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new RetentionApi(config);

  const body = {
    // OrgRetentionSettingsPatchRequest
    orgRetentionSettingsPatchRequest: ...,
  } satisfies PatchRetentionSettingsApiV1RetentionSettingsPatchRequest;

  try {
    const data = await api.patchRetentionSettingsApiV1RetentionSettingsPatch(body);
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
| **orgRetentionSettingsPatchRequest** | [OrgRetentionSettingsPatchRequest](OrgRetentionSettingsPatchRequest.md) |  | |

### Return type

[**OrgRetentionSettingsRead**](OrgRetentionSettingsRead.md)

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

