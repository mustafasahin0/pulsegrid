# SearchApi

All URIs are relative to *http://localhost*

| Method | HTTP request | Description |
|------------- | ------------- | -------------|
| [**createSavedSearchApiV1SearchSavedPost**](SearchApi.md#createsavedsearchapiv1searchsavedpost) | **POST** /api/v1/search/saved | Create Saved Search |
| [**deleteSavedSearchApiV1SearchSavedSavedIdDelete**](SearchApi.md#deletesavedsearchapiv1searchsavedsavediddelete) | **DELETE** /api/v1/search/saved/{saved_id} | Delete Saved Search |
| [**getSavedSearchApiV1SearchSavedSavedIdGet**](SearchApi.md#getsavedsearchapiv1searchsavedsavedidget) | **GET** /api/v1/search/saved/{saved_id} | Get Saved Search |
| [**globalSearchApiV1SearchGet**](SearchApi.md#globalsearchapiv1searchget) | **GET** /api/v1/search | Global Search |
| [**listSavedSearchesApiV1SearchSavedGet**](SearchApi.md#listsavedsearchesapiv1searchsavedget) | **GET** /api/v1/search/saved | List Saved Searches |
| [**updateSavedSearchApiV1SearchSavedSavedIdPatch**](SearchApi.md#updatesavedsearchapiv1searchsavedsavedidpatch) | **PATCH** /api/v1/search/saved/{saved_id} | Update Saved Search |



## createSavedSearchApiV1SearchSavedPost

> SavedSearchRead createSavedSearchApiV1SearchSavedPost(savedSearchCreateRequest)

Create Saved Search

### Example

```ts
import {
  Configuration,
  SearchApi,
} from '@pulsegrid/sdk';
import type { CreateSavedSearchApiV1SearchSavedPostRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new SearchApi(config);

  const body = {
    // SavedSearchCreateRequest
    savedSearchCreateRequest: ...,
  } satisfies CreateSavedSearchApiV1SearchSavedPostRequest;

  try {
    const data = await api.createSavedSearchApiV1SearchSavedPost(body);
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
| **savedSearchCreateRequest** | [SavedSearchCreateRequest](SavedSearchCreateRequest.md) |  | |

### Return type

[**SavedSearchRead**](SavedSearchRead.md)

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


## deleteSavedSearchApiV1SearchSavedSavedIdDelete

> deleteSavedSearchApiV1SearchSavedSavedIdDelete(savedId)

Delete Saved Search

### Example

```ts
import {
  Configuration,
  SearchApi,
} from '@pulsegrid/sdk';
import type { DeleteSavedSearchApiV1SearchSavedSavedIdDeleteRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new SearchApi(config);

  const body = {
    // number
    savedId: 56,
  } satisfies DeleteSavedSearchApiV1SearchSavedSavedIdDeleteRequest;

  try {
    const data = await api.deleteSavedSearchApiV1SearchSavedSavedIdDelete(body);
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
| **savedId** | `number` |  | [Defaults to `undefined`] |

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


## getSavedSearchApiV1SearchSavedSavedIdGet

> SavedSearchRead getSavedSearchApiV1SearchSavedSavedIdGet(savedId)

Get Saved Search

### Example

```ts
import {
  Configuration,
  SearchApi,
} from '@pulsegrid/sdk';
import type { GetSavedSearchApiV1SearchSavedSavedIdGetRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new SearchApi(config);

  const body = {
    // number
    savedId: 56,
  } satisfies GetSavedSearchApiV1SearchSavedSavedIdGetRequest;

  try {
    const data = await api.getSavedSearchApiV1SearchSavedSavedIdGet(body);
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
| **savedId** | `number` |  | [Defaults to `undefined`] |

### Return type

[**SavedSearchRead**](SavedSearchRead.md)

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


## globalSearchApiV1SearchGet

> GlobalSearchResponse globalSearchApiV1SearchGet(q, types)

Global Search

Case-insensitive, org-scoped search grouped by entity type.

### Example

```ts
import {
  Configuration,
  SearchApi,
} from '@pulsegrid/sdk';
import type { GlobalSearchApiV1SearchGetRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new SearchApi(config);

  const body = {
    // string
    q: q_example,
    // string (optional)
    types: types_example,
  } satisfies GlobalSearchApiV1SearchGetRequest;

  try {
    const data = await api.globalSearchApiV1SearchGet(body);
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
| **q** | `string` |  | [Defaults to `undefined`] |
| **types** | `string` |  | [Optional] [Defaults to `undefined`] |

### Return type

[**GlobalSearchResponse**](GlobalSearchResponse.md)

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


## listSavedSearchesApiV1SearchSavedGet

> Array&lt;SavedSearchRead&gt; listSavedSearchesApiV1SearchSavedGet()

List Saved Searches

The caller\&#39;s saved queries — alphabetical by name.

### Example

```ts
import {
  Configuration,
  SearchApi,
} from '@pulsegrid/sdk';
import type { ListSavedSearchesApiV1SearchSavedGetRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new SearchApi(config);

  try {
    const data = await api.listSavedSearchesApiV1SearchSavedGet();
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

[**Array&lt;SavedSearchRead&gt;**](SavedSearchRead.md)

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


## updateSavedSearchApiV1SearchSavedSavedIdPatch

> SavedSearchRead updateSavedSearchApiV1SearchSavedSavedIdPatch(savedId, savedSearchPatchRequest)

Update Saved Search

### Example

```ts
import {
  Configuration,
  SearchApi,
} from '@pulsegrid/sdk';
import type { UpdateSavedSearchApiV1SearchSavedSavedIdPatchRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new SearchApi(config);

  const body = {
    // number
    savedId: 56,
    // SavedSearchPatchRequest
    savedSearchPatchRequest: ...,
  } satisfies UpdateSavedSearchApiV1SearchSavedSavedIdPatchRequest;

  try {
    const data = await api.updateSavedSearchApiV1SearchSavedSavedIdPatch(body);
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
| **savedId** | `number` |  | [Defaults to `undefined`] |
| **savedSearchPatchRequest** | [SavedSearchPatchRequest](SavedSearchPatchRequest.md) |  | |

### Return type

[**SavedSearchRead**](SavedSearchRead.md)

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

