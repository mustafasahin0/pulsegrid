# CrateApiAiSettingsApi

All URIs are relative to *http://localhost*

| Method | HTTP request | Description |
|------------- | ------------- | -------------|
| [**clearAiByokKey**](CrateApiAiSettingsApi.md#clearaibyokkey) | **DELETE** /api/v1/ai-settings/byok |  |
| [**getAiSettings**](CrateApiAiSettingsApi.md#getaisettings) | **GET** /api/v1/ai-settings |  |
| [**setAiByokKey**](CrateApiAiSettingsApi.md#setaibyokkey) | **POST** /api/v1/ai-settings/byok |  |
| [**updateAiSettings**](CrateApiAiSettingsApi.md#updateaisettings) | **PATCH** /api/v1/ai-settings |  |



## clearAiByokKey

> AiByokStatus clearAiByokKey()



### Example

```ts
import {
  Configuration,
  CrateApiAiSettingsApi,
} from '@pulsegrid/sdk';
import type { ClearAiByokKeyRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // Configure HTTP bearer authorization: bearer_auth
    accessToken: "YOUR BEARER TOKEN",
  });
  const api = new CrateApiAiSettingsApi(config);

  try {
    const data = await api.clearAiByokKey();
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

[**AiByokStatus**](AiByokStatus.md)

### Authorization

[bearer_auth](../README.md#bearer_auth)

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | BYOK key cleared |  -  |
| **403** | Requires human owner/admin |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## getAiSettings

> AiSettingsRead getAiSettings()



### Example

```ts
import {
  Configuration,
  CrateApiAiSettingsApi,
} from '@pulsegrid/sdk';
import type { GetAiSettingsRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: ApiKeyHeader
    apiKey: "YOUR API KEY",
    // Configure HTTP bearer authorization: bearer_auth
    accessToken: "YOUR BEARER TOKEN",
  });
  const api = new CrateApiAiSettingsApi(config);

  try {
    const data = await api.getAiSettings();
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

[**AiSettingsRead**](AiSettingsRead.md)

### Authorization

[ApiKeyHeader](../README.md#ApiKeyHeader), [bearer_auth](../README.md#bearer_auth)

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | AI settings for the current org |  -  |
| **401** | Unauthorized |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## setAiByokKey

> AiByokStatus setAiByokKey(body)



### Example

```ts
import {
  Configuration,
  CrateApiAiSettingsApi,
} from '@pulsegrid/sdk';
import type { SetAiByokKeyRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // Configure HTTP bearer authorization: bearer_auth
    accessToken: "YOUR BEARER TOKEN",
  });
  const api = new CrateApiAiSettingsApi(config);

  const body = {
    // any | BYOK API key (stored hash-only, never returned again)
    body: ...,
  } satisfies SetAiByokKeyRequest;

  try {
    const data = await api.setAiByokKey(body);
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
| **body** | `any` | BYOK API key (stored hash-only, never returned again) | |

### Return type

[**AiByokStatus**](AiByokStatus.md)

### Authorization

[bearer_auth](../README.md#bearer_auth)

### HTTP request headers

- **Content-Type**: `application/json`
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | BYOK key stored |  -  |
| **403** | Requires human owner/admin |  -  |
| **422** | Validation error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## updateAiSettings

> AiSettingsRead updateAiSettings(body)



### Example

```ts
import {
  Configuration,
  CrateApiAiSettingsApi,
} from '@pulsegrid/sdk';
import type { UpdateAiSettingsRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // Configure HTTP bearer authorization: bearer_auth
    accessToken: "YOUR BEARER TOKEN",
  });
  const api = new CrateApiAiSettingsApi(config);

  const body = {
    // any | Partial AI settings update
    body: ...,
  } satisfies UpdateAiSettingsRequest;

  try {
    const data = await api.updateAiSettings(body);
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
| **body** | `any` | Partial AI settings update | |

### Return type

[**AiSettingsRead**](AiSettingsRead.md)

### Authorization

[bearer_auth](../README.md#bearer_auth)

### HTTP request headers

- **Content-Type**: `application/json`
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Updated AI settings |  -  |
| **403** | Requires human owner/admin |  -  |
| **422** | Validation error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)

