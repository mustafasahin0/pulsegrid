# SlosApi

All URIs are relative to *http://localhost*

| Method | HTTP request | Description |
|------------- | ------------- | -------------|
| [**createSloApiV1SlosPost**](SlosApi.md#createsloapiv1slospost) | **POST** /api/v1/slos | Create Slo |
| [**deleteSloApiV1SlosSloIdDelete**](SlosApi.md#deletesloapiv1slossloiddelete) | **DELETE** /api/v1/slos/{slo_id} | Delete Slo |
| [**listSlosApiV1SlosGet**](SlosApi.md#listslosapiv1slosget) | **GET** /api/v1/slos | List Slos |
| [**updateSloApiV1SlosSloIdPatch**](SlosApi.md#updatesloapiv1slossloidpatch) | **PATCH** /api/v1/slos/{slo_id} | Update Slo |



## createSloApiV1SlosPost

> SloTargetRead createSloApiV1SlosPost(sloTargetCreateRequest)

Create Slo

### Example

```ts
import {
  Configuration,
  SlosApi,
} from '@pulsegrid/sdk';
import type { CreateSloApiV1SlosPostRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new SlosApi(config);

  const body = {
    // SloTargetCreateRequest
    sloTargetCreateRequest: ...,
  } satisfies CreateSloApiV1SlosPostRequest;

  try {
    const data = await api.createSloApiV1SlosPost(body);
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
| **sloTargetCreateRequest** | [SloTargetCreateRequest](SloTargetCreateRequest.md) |  | |

### Return type

[**SloTargetRead**](SloTargetRead.md)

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


## deleteSloApiV1SlosSloIdDelete

> deleteSloApiV1SlosSloIdDelete(sloId)

Delete Slo

### Example

```ts
import {
  Configuration,
  SlosApi,
} from '@pulsegrid/sdk';
import type { DeleteSloApiV1SlosSloIdDeleteRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new SlosApi(config);

  const body = {
    // number
    sloId: 56,
  } satisfies DeleteSloApiV1SlosSloIdDeleteRequest;

  try {
    const data = await api.deleteSloApiV1SlosSloIdDelete(body);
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
| **sloId** | `number` |  | [Defaults to `undefined`] |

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


## listSlosApiV1SlosGet

> Array&lt;SloTargetRead&gt; listSlosApiV1SlosGet()

List Slos

### Example

```ts
import {
  Configuration,
  SlosApi,
} from '@pulsegrid/sdk';
import type { ListSlosApiV1SlosGetRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new SlosApi(config);

  try {
    const data = await api.listSlosApiV1SlosGet();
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

[**Array&lt;SloTargetRead&gt;**](SloTargetRead.md)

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


## updateSloApiV1SlosSloIdPatch

> SloTargetRead updateSloApiV1SlosSloIdPatch(sloId, sloTargetUpdateRequest)

Update Slo

### Example

```ts
import {
  Configuration,
  SlosApi,
} from '@pulsegrid/sdk';
import type { UpdateSloApiV1SlosSloIdPatchRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new SlosApi(config);

  const body = {
    // number
    sloId: 56,
    // SloTargetUpdateRequest
    sloTargetUpdateRequest: ...,
  } satisfies UpdateSloApiV1SlosSloIdPatchRequest;

  try {
    const data = await api.updateSloApiV1SlosSloIdPatch(body);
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
| **sloId** | `number` |  | [Defaults to `undefined`] |
| **sloTargetUpdateRequest** | [SloTargetUpdateRequest](SloTargetUpdateRequest.md) |  | |

### Return type

[**SloTargetRead**](SloTargetRead.md)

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

