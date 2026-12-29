# CrateApiSearchApi

All URIs are relative to *http://localhost*

| Method | HTTP request | Description |
|------------- | ------------- | -------------|
| [**createSavedSearch**](CrateApiSearchApi.md#createsavedsearch) | **POST** /api/v1/search/saved |  |
| [**deleteSavedSearch**](CrateApiSearchApi.md#deletesavedsearch) | **DELETE** /api/v1/search/saved/{saved_id} |  |
| [**getSavedSearch**](CrateApiSearchApi.md#getsavedsearch) | **GET** /api/v1/search/saved/{saved_id} |  |
| [**globalSearch**](CrateApiSearchApi.md#globalsearch) | **GET** /api/v1/search |  |
| [**listSavedSearches**](CrateApiSearchApi.md#listsavedsearches) | **GET** /api/v1/search/saved |  |
| [**updateSavedSearch**](CrateApiSearchApi.md#updatesavedsearch) | **PATCH** /api/v1/search/saved/{saved_id} |  |



## createSavedSearch

> createSavedSearch(body)



### Example

```ts
import {
  Configuration,
  CrateApiSearchApi,
} from '@pulsegrid/sdk';
import type { CreateSavedSearchRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const api = new CrateApiSearchApi();

  const body = {
    // any | SavedSearchCreateRequest
    body: ...,
  } satisfies CreateSavedSearchRequest;

  try {
    const data = await api.createSavedSearch(body);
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
| **body** | `any` | SavedSearchCreateRequest | |

### Return type

`void` (Empty response body)

### Authorization

No authorization required

### HTTP request headers

- **Content-Type**: `application/json`
- **Accept**: Not defined


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **401** | Unauthorized |  -  |
| **403** | Requires a writer role |  -  |
| **410** | Manual saved-search creation is deprecated; use the copilot\&#39;s natural-language search intent |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## deleteSavedSearch

> deleteSavedSearch(savedId)



### Example

```ts
import {
  Configuration,
  CrateApiSearchApi,
} from '@pulsegrid/sdk';
import type { DeleteSavedSearchRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const api = new CrateApiSearchApi();

  const body = {
    // number | Saved search id
    savedId: 56,
  } satisfies DeleteSavedSearchRequest;

  try {
    const data = await api.deleteSavedSearch(body);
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
| **savedId** | `number` | Saved search id | [Defaults to `undefined`] |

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
| **401** | Unauthorized |  -  |
| **403** | Requires a writer role |  -  |
| **404** | Saved search not found |  -  |
| **410** | Manual saved-search deletion is deprecated; use the copilot\&#39;s natural-language search intent |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## getSavedSearch

> SavedSearchRead getSavedSearch(savedId)



### Example

```ts
import {
  Configuration,
  CrateApiSearchApi,
} from '@pulsegrid/sdk';
import type { GetSavedSearchRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const api = new CrateApiSearchApi();

  const body = {
    // number | Saved search id
    savedId: 56,
  } satisfies GetSavedSearchRequest;

  try {
    const data = await api.getSavedSearch(body);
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
| **savedId** | `number` | Saved search id | [Defaults to `undefined`] |

### Return type

[**SavedSearchRead**](SavedSearchRead.md)

### Authorization

No authorization required

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Saved query |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## globalSearch

> GlobalSearchResponse globalSearch(q, types)



### Example

```ts
import {
  Configuration,
  CrateApiSearchApi,
} from '@pulsegrid/sdk';
import type { GlobalSearchRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const api = new CrateApiSearchApi();

  const body = {
    // string | Search text (1-200 chars)
    q: q_example,
    // string | Comma-separated entity types (optional)
    types: types_example,
  } satisfies GlobalSearchRequest;

  try {
    const data = await api.globalSearch(body);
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
| **q** | `string` | Search text (1-200 chars) | [Defaults to `undefined`] |
| **types** | `string` | Comma-separated entity types | [Optional] [Defaults to `undefined`] |

### Return type

[**GlobalSearchResponse**](GlobalSearchResponse.md)

### Authorization

No authorization required

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Grouped search results |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## listSavedSearches

> Array&lt;SavedSearchRead&gt; listSavedSearches()



### Example

```ts
import {
  Configuration,
  CrateApiSearchApi,
} from '@pulsegrid/sdk';
import type { ListSavedSearchesRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const api = new CrateApiSearchApi();

  try {
    const data = await api.listSavedSearches();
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

No authorization required

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Caller\&#39;s saved queries |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## updateSavedSearch

> updateSavedSearch(savedId, body)



### Example

```ts
import {
  Configuration,
  CrateApiSearchApi,
} from '@pulsegrid/sdk';
import type { UpdateSavedSearchRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const api = new CrateApiSearchApi();

  const body = {
    // number | Saved search id
    savedId: 56,
    // any | SavedSearchPatchRequest
    body: ...,
  } satisfies UpdateSavedSearchRequest;

  try {
    const data = await api.updateSavedSearch(body);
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
| **savedId** | `number` | Saved search id | [Defaults to `undefined`] |
| **body** | `any` | SavedSearchPatchRequest | |

### Return type

`void` (Empty response body)

### Authorization

No authorization required

### HTTP request headers

- **Content-Type**: `application/json`
- **Accept**: Not defined


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **401** | Unauthorized |  -  |
| **403** | Requires a writer role |  -  |
| **404** | Saved search not found |  -  |
| **410** | Manual saved-search edits are deprecated; use the copilot\&#39;s natural-language search intent |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)

