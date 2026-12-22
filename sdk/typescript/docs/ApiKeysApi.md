# ApiKeysApi

All URIs are relative to *http://localhost*

| Method | HTTP request | Description |
|------------- | ------------- | -------------|
| [**createApiKeyApiV1ApiKeysPost**](ApiKeysApi.md#createapikeyapiv1apikeyspost) | **POST** /api/v1/api-keys | Create Api Key |
| [**deleteApiKeyApiV1ApiKeysKeyIdDelete**](ApiKeysApi.md#deleteapikeyapiv1apikeyskeyiddelete) | **DELETE** /api/v1/api-keys/{key_id} | Delete Api Key |
| [**listApiKeysApiV1ApiKeysGet**](ApiKeysApi.md#listapikeysapiv1apikeysget) | **GET** /api/v1/api-keys | List Api Keys |



## createApiKeyApiV1ApiKeysPost

> ApiKeyCreated createApiKeyApiV1ApiKeysPost(apiKeyCreateRequest)

Create Api Key

### Example

```ts
import {
  Configuration,
  ApiKeysApi,
} from '@pulsegrid/sdk';
import type { CreateApiKeyApiV1ApiKeysPostRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new ApiKeysApi(config);

  const body = {
    // ApiKeyCreateRequest
    apiKeyCreateRequest: ...,
  } satisfies CreateApiKeyApiV1ApiKeysPostRequest;

  try {
    const data = await api.createApiKeyApiV1ApiKeysPost(body);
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
| **apiKeyCreateRequest** | [ApiKeyCreateRequest](ApiKeyCreateRequest.md) |  | |

### Return type

[**ApiKeyCreated**](ApiKeyCreated.md)

### Authorization

[APIKeyHeader](../README.md#APIKeyHeader), [OAuth2PasswordBearer password](../README.md#OAuth2PasswordBearer-password)

### HTTP request headers

- **Content-Type**: `application/json`
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **201** | Successful Response |  -  |
| **422** | Validation Error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## deleteApiKeyApiV1ApiKeysKeyIdDelete

> deleteApiKeyApiV1ApiKeysKeyIdDelete(keyId)

Delete Api Key

### Example

```ts
import {
  Configuration,
  ApiKeysApi,
} from '@pulsegrid/sdk';
import type { DeleteApiKeyApiV1ApiKeysKeyIdDeleteRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new ApiKeysApi(config);

  const body = {
    // number
    keyId: 56,
  } satisfies DeleteApiKeyApiV1ApiKeysKeyIdDeleteRequest;

  try {
    const data = await api.deleteApiKeyApiV1ApiKeysKeyIdDelete(body);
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
| **keyId** | `number` |  | [Defaults to `undefined`] |

### Return type

`void` (Empty response body)

### Authorization

[APIKeyHeader](../README.md#APIKeyHeader), [OAuth2PasswordBearer password](../README.md#OAuth2PasswordBearer-password)

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **204** | Successful Response |  -  |
| **422** | Validation Error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## listApiKeysApiV1ApiKeysGet

> Array&lt;ApiKeyRead&gt; listApiKeysApiV1ApiKeysGet()

List Api Keys

### Example

```ts
import {
  Configuration,
  ApiKeysApi,
} from '@pulsegrid/sdk';
import type { ListApiKeysApiV1ApiKeysGetRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new ApiKeysApi(config);

  try {
    const data = await api.listApiKeysApiV1ApiKeysGet();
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

[APIKeyHeader](../README.md#APIKeyHeader), [OAuth2PasswordBearer password](../README.md#OAuth2PasswordBearer-password)

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Successful Response |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)

