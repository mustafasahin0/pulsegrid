# CrateApiApiKeysApi

All URIs are relative to *http://localhost*

| Method | HTTP request | Description |
|------------- | ------------- | -------------|
| [**createApiKey**](CrateApiApiKeysApi.md#createapikey) | **POST** /api/v1/api-keys |  |
| [**deleteApiKey**](CrateApiApiKeysApi.md#deleteapikey) | **DELETE** /api/v1/api-keys/{key_id} |  |
| [**listApiKeys**](CrateApiApiKeysApi.md#listapikeys) | **GET** /api/v1/api-keys |  |



## createApiKey

> ApiKeyCreated createApiKey(body)



### Example

```ts
import {
  Configuration,
  CrateApiApiKeysApi,
} from '@pulsegrid/sdk';
import type { CreateApiKeyRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const api = new CrateApiApiKeysApi();

  const body = {
    // any | ApiKeyCreateRequest
    body: ...,
  } satisfies CreateApiKeyRequest;

  try {
    const data = await api.createApiKey(body);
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
| **body** | `any` | ApiKeyCreateRequest | |

### Return type

[**ApiKeyCreated**](ApiKeyCreated.md)

### Authorization

No authorization required

### HTTP request headers

- **Content-Type**: `application/json`
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **201** | Created API key (raw key shown once) |  -  |
| **401** | Unauthorized |  -  |
| **403** | Requires role: owner, admin, or API-key principal |  -  |
| **422** | Validation error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## deleteApiKey

> deleteApiKey(keyId)



### Example

```ts
import {
  Configuration,
  CrateApiApiKeysApi,
} from '@pulsegrid/sdk';
import type { DeleteApiKeyRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const api = new CrateApiApiKeysApi();

  const body = {
    // number | API key id
    keyId: 56,
  } satisfies DeleteApiKeyRequest;

  try {
    const data = await api.deleteApiKey(body);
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
| **keyId** | `number` | API key id | [Defaults to `undefined`] |

### Return type

`void` (Empty response body)

### Authorization

No authorization required

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: Not defined


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **204** | API key revoked |  -  |
| **401** | Unauthorized |  -  |
| **403** | Requires role: owner, admin, or API-key principal |  -  |
| **404** | API key not found |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## listApiKeys

> Array&lt;ApiKeyRead&gt; listApiKeys()



### Example

```ts
import {
  Configuration,
  CrateApiApiKeysApi,
} from '@pulsegrid/sdk';
import type { ListApiKeysRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: ApiKeyHeader
    apiKey: "YOUR API KEY",
    // Configure HTTP bearer authorization: bearer_auth
    accessToken: "YOUR BEARER TOKEN",
  });
  const api = new CrateApiApiKeysApi(config);

  try {
    const data = await api.listApiKeys();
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

[**Array&lt;ApiKeyRead&gt;**](ApiKeyRead.md)

### Authorization

[ApiKeyHeader](../README.md#ApiKeyHeader), [bearer_auth](../README.md#bearer_auth)

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | API keys for the current org |  -  |
| **401** | Unauthorized |  -  |
| **403** | API-key principal |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)

