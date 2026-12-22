# SilencesApi

All URIs are relative to *http://localhost*

| Method | HTTP request | Description |
|------------- | ------------- | -------------|
| [**createSilenceApiV1SilencesPost**](SilencesApi.md#createsilenceapiv1silencespost) | **POST** /api/v1/silences | Create Silence |
| [**deleteSilenceApiV1SilencesSilenceIdDelete**](SilencesApi.md#deletesilenceapiv1silencessilenceiddelete) | **DELETE** /api/v1/silences/{silence_id} | Delete Silence |
| [**expireSilenceApiV1SilencesSilenceIdExpirePost**](SilencesApi.md#expiresilenceapiv1silencessilenceidexpirepost) | **POST** /api/v1/silences/{silence_id}/expire | Expire Silence |
| [**listActiveSilencesApiV1SilencesActiveGet**](SilencesApi.md#listactivesilencesapiv1silencesactiveget) | **GET** /api/v1/silences/active | List Active Silences |
| [**listSilencesApiV1SilencesGet**](SilencesApi.md#listsilencesapiv1silencesget) | **GET** /api/v1/silences | List Silences |
| [**updateSilenceApiV1SilencesSilenceIdPatch**](SilencesApi.md#updatesilenceapiv1silencessilenceidpatch) | **PATCH** /api/v1/silences/{silence_id} | Update Silence |



## createSilenceApiV1SilencesPost

> AlertSilenceRead createSilenceApiV1SilencesPost(alertSilenceCreateRequest)

Create Silence

### Example

```ts
import {
  Configuration,
  SilencesApi,
} from '@pulsegrid/sdk';
import type { CreateSilenceApiV1SilencesPostRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new SilencesApi(config);

  const body = {
    // AlertSilenceCreateRequest
    alertSilenceCreateRequest: ...,
  } satisfies CreateSilenceApiV1SilencesPostRequest;

  try {
    const data = await api.createSilenceApiV1SilencesPost(body);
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
| **alertSilenceCreateRequest** | [AlertSilenceCreateRequest](AlertSilenceCreateRequest.md) |  | |

### Return type

[**AlertSilenceRead**](AlertSilenceRead.md)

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


## deleteSilenceApiV1SilencesSilenceIdDelete

> deleteSilenceApiV1SilencesSilenceIdDelete(silenceId)

Delete Silence

### Example

```ts
import {
  Configuration,
  SilencesApi,
} from '@pulsegrid/sdk';
import type { DeleteSilenceApiV1SilencesSilenceIdDeleteRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new SilencesApi(config);

  const body = {
    // number
    silenceId: 56,
  } satisfies DeleteSilenceApiV1SilencesSilenceIdDeleteRequest;

  try {
    const data = await api.deleteSilenceApiV1SilencesSilenceIdDelete(body);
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
| **silenceId** | `number` |  | [Defaults to `undefined`] |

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


## expireSilenceApiV1SilencesSilenceIdExpirePost

> AlertSilenceRead expireSilenceApiV1SilencesSilenceIdExpirePost(silenceId)

Expire Silence

Deactivate a silence early — stops suppressing immediately.

### Example

```ts
import {
  Configuration,
  SilencesApi,
} from '@pulsegrid/sdk';
import type { ExpireSilenceApiV1SilencesSilenceIdExpirePostRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new SilencesApi(config);

  const body = {
    // number
    silenceId: 56,
  } satisfies ExpireSilenceApiV1SilencesSilenceIdExpirePostRequest;

  try {
    const data = await api.expireSilenceApiV1SilencesSilenceIdExpirePost(body);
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
| **silenceId** | `number` |  | [Defaults to `undefined`] |

### Return type

[**AlertSilenceRead**](AlertSilenceRead.md)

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


## listActiveSilencesApiV1SilencesActiveGet

> Array&lt;AlertSilenceRead&gt; listActiveSilencesApiV1SilencesActiveGet()

List Active Silences

Silences suppressing right now: active and window covering &#x60;&#x60;now&#x60;&#x60;.

### Example

```ts
import {
  Configuration,
  SilencesApi,
} from '@pulsegrid/sdk';
import type { ListActiveSilencesApiV1SilencesActiveGetRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new SilencesApi(config);

  try {
    const data = await api.listActiveSilencesApiV1SilencesActiveGet();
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

[**Array&lt;AlertSilenceRead&gt;**](AlertSilenceRead.md)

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


## listSilencesApiV1SilencesGet

> Array&lt;AlertSilenceRead&gt; listSilencesApiV1SilencesGet()

List Silences

### Example

```ts
import {
  Configuration,
  SilencesApi,
} from '@pulsegrid/sdk';
import type { ListSilencesApiV1SilencesGetRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new SilencesApi(config);

  try {
    const data = await api.listSilencesApiV1SilencesGet();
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

[**Array&lt;AlertSilenceRead&gt;**](AlertSilenceRead.md)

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


## updateSilenceApiV1SilencesSilenceIdPatch

> AlertSilenceRead updateSilenceApiV1SilencesSilenceIdPatch(silenceId, alertSilencePatchRequest)

Update Silence

### Example

```ts
import {
  Configuration,
  SilencesApi,
} from '@pulsegrid/sdk';
import type { UpdateSilenceApiV1SilencesSilenceIdPatchRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new SilencesApi(config);

  const body = {
    // number
    silenceId: 56,
    // AlertSilencePatchRequest
    alertSilencePatchRequest: ...,
  } satisfies UpdateSilenceApiV1SilencesSilenceIdPatchRequest;

  try {
    const data = await api.updateSilenceApiV1SilencesSilenceIdPatch(body);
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
| **silenceId** | `number` |  | [Defaults to `undefined`] |
| **alertSilencePatchRequest** | [AlertSilencePatchRequest](AlertSilencePatchRequest.md) |  | |

### Return type

[**AlertSilenceRead**](AlertSilenceRead.md)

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

