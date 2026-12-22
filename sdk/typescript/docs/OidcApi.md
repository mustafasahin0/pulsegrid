# OidcApi

All URIs are relative to *http://localhost*

| Method | HTTP request | Description |
|------------- | ------------- | -------------|
| [**createProviderApiV1OidcProvidersPost**](OidcApi.md#createproviderapiv1oidcproviderspost) | **POST** /api/v1/oidc-providers | Create Provider |
| [**deleteProviderApiV1OidcProvidersProviderIdDelete**](OidcApi.md#deleteproviderapiv1oidcprovidersprovideriddelete) | **DELETE** /api/v1/oidc-providers/{provider_id} | Delete Provider |
| [**getProviderApiV1OidcProvidersProviderIdGet**](OidcApi.md#getproviderapiv1oidcprovidersprovideridget) | **GET** /api/v1/oidc-providers/{provider_id} | Get Provider |
| [**listProvidersApiV1OidcProvidersGet**](OidcApi.md#listprovidersapiv1oidcprovidersget) | **GET** /api/v1/oidc-providers | List Providers |
| [**testProviderApiV1OidcProvidersProviderIdTestPost**](OidcApi.md#testproviderapiv1oidcprovidersprovideridtestpost) | **POST** /api/v1/oidc-providers/{provider_id}/test | Test Provider |
| [**updateProviderApiV1OidcProvidersProviderIdPatch**](OidcApi.md#updateproviderapiv1oidcprovidersprovideridpatch) | **PATCH** /api/v1/oidc-providers/{provider_id} | Update Provider |



## createProviderApiV1OidcProvidersPost

> OidcProviderCreateResponse createProviderApiV1OidcProvidersPost(oidcProviderCreate)

Create Provider

### Example

```ts
import {
  Configuration,
  OidcApi,
} from '@pulsegrid/sdk';
import type { CreateProviderApiV1OidcProvidersPostRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new OidcApi(config);

  const body = {
    // OidcProviderCreate
    oidcProviderCreate: ...,
  } satisfies CreateProviderApiV1OidcProvidersPostRequest;

  try {
    const data = await api.createProviderApiV1OidcProvidersPost(body);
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
| **oidcProviderCreate** | [OidcProviderCreate](OidcProviderCreate.md) |  | |

### Return type

[**OidcProviderCreateResponse**](OidcProviderCreateResponse.md)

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


## deleteProviderApiV1OidcProvidersProviderIdDelete

> deleteProviderApiV1OidcProvidersProviderIdDelete(providerId)

Delete Provider

### Example

```ts
import {
  Configuration,
  OidcApi,
} from '@pulsegrid/sdk';
import type { DeleteProviderApiV1OidcProvidersProviderIdDeleteRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new OidcApi(config);

  const body = {
    // number
    providerId: 56,
  } satisfies DeleteProviderApiV1OidcProvidersProviderIdDeleteRequest;

  try {
    const data = await api.deleteProviderApiV1OidcProvidersProviderIdDelete(body);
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
| **providerId** | `number` |  | [Defaults to `undefined`] |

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


## getProviderApiV1OidcProvidersProviderIdGet

> OidcProviderRead getProviderApiV1OidcProvidersProviderIdGet(providerId)

Get Provider

### Example

```ts
import {
  Configuration,
  OidcApi,
} from '@pulsegrid/sdk';
import type { GetProviderApiV1OidcProvidersProviderIdGetRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new OidcApi(config);

  const body = {
    // number
    providerId: 56,
  } satisfies GetProviderApiV1OidcProvidersProviderIdGetRequest;

  try {
    const data = await api.getProviderApiV1OidcProvidersProviderIdGet(body);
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
| **providerId** | `number` |  | [Defaults to `undefined`] |

### Return type

[**OidcProviderRead**](OidcProviderRead.md)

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


## listProvidersApiV1OidcProvidersGet

> OidcProviderListResponse listProvidersApiV1OidcProvidersGet(limit, offset)

List Providers

### Example

```ts
import {
  Configuration,
  OidcApi,
} from '@pulsegrid/sdk';
import type { ListProvidersApiV1OidcProvidersGetRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new OidcApi(config);

  const body = {
    // number (optional)
    limit: 56,
    // number (optional)
    offset: 56,
  } satisfies ListProvidersApiV1OidcProvidersGetRequest;

  try {
    const data = await api.listProvidersApiV1OidcProvidersGet(body);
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

### Return type

[**OidcProviderListResponse**](OidcProviderListResponse.md)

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


## testProviderApiV1OidcProvidersProviderIdTestPost

> OidcProviderTestResult testProviderApiV1OidcProvidersProviderIdTestPost(providerId)

Test Provider

### Example

```ts
import {
  Configuration,
  OidcApi,
} from '@pulsegrid/sdk';
import type { TestProviderApiV1OidcProvidersProviderIdTestPostRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new OidcApi(config);

  const body = {
    // number
    providerId: 56,
  } satisfies TestProviderApiV1OidcProvidersProviderIdTestPostRequest;

  try {
    const data = await api.testProviderApiV1OidcProvidersProviderIdTestPost(body);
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
| **providerId** | `number` |  | [Defaults to `undefined`] |

### Return type

[**OidcProviderTestResult**](OidcProviderTestResult.md)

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


## updateProviderApiV1OidcProvidersProviderIdPatch

> OidcProviderRead updateProviderApiV1OidcProvidersProviderIdPatch(providerId, oidcProviderUpdate)

Update Provider

### Example

```ts
import {
  Configuration,
  OidcApi,
} from '@pulsegrid/sdk';
import type { UpdateProviderApiV1OidcProvidersProviderIdPatchRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new OidcApi(config);

  const body = {
    // number
    providerId: 56,
    // OidcProviderUpdate
    oidcProviderUpdate: ...,
  } satisfies UpdateProviderApiV1OidcProvidersProviderIdPatchRequest;

  try {
    const data = await api.updateProviderApiV1OidcProvidersProviderIdPatch(body);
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
| **providerId** | `number` |  | [Defaults to `undefined`] |
| **oidcProviderUpdate** | [OidcProviderUpdate](OidcProviderUpdate.md) |  | |

### Return type

[**OidcProviderRead**](OidcProviderRead.md)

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

