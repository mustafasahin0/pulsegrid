# ActionItemsApi

All URIs are relative to *http://localhost*

| Method | HTTP request | Description |
|------------- | ------------- | -------------|
| [**actionItemSummaryApiV1ActionItemsSummaryGet**](ActionItemsApi.md#actionitemsummaryapiv1actionitemssummaryget) | **GET** /api/v1/action-items/summary | Action Item Summary |
| [**createActionItemApiV1ActionItemsPost**](ActionItemsApi.md#createactionitemapiv1actionitemspost) | **POST** /api/v1/action-items | Create Action Item |
| [**deleteActionItemApiV1ActionItemsItemIdDelete**](ActionItemsApi.md#deleteactionitemapiv1actionitemsitemiddelete) | **DELETE** /api/v1/action-items/{item_id} | Delete Action Item |
| [**getActionItemApiV1ActionItemsItemIdGet**](ActionItemsApi.md#getactionitemapiv1actionitemsitemidget) | **GET** /api/v1/action-items/{item_id} | Get Action Item |
| [**listActionItemsApiV1ActionItemsGet**](ActionItemsApi.md#listactionitemsapiv1actionitemsget) | **GET** /api/v1/action-items | List Action Items |
| [**listIncidentActionItemsApiV1IncidentsIncidentIdActionItemsGet**](ActionItemsApi.md#listincidentactionitemsapiv1incidentsincidentidactionitemsget) | **GET** /api/v1/incidents/{incident_id}/action-items | List Incident Action Items |
| [**patchActionItemApiV1ActionItemsItemIdPatch**](ActionItemsApi.md#patchactionitemapiv1actionitemsitemidpatch) | **PATCH** /api/v1/action-items/{item_id} | Patch Action Item |



## actionItemSummaryApiV1ActionItemsSummaryGet

> ActionItemSummary actionItemSummaryApiV1ActionItemsSummaryGet()

Action Item Summary

### Example

```ts
import {
  Configuration,
  ActionItemsApi,
} from '@pulsegrid/sdk';
import type { ActionItemSummaryApiV1ActionItemsSummaryGetRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new ActionItemsApi(config);

  try {
    const data = await api.actionItemSummaryApiV1ActionItemsSummaryGet();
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

[**ActionItemSummary**](ActionItemSummary.md)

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


## createActionItemApiV1ActionItemsPost

> ActionItemRead createActionItemApiV1ActionItemsPost(actionItemCreateRequest)

Create Action Item

### Example

```ts
import {
  Configuration,
  ActionItemsApi,
} from '@pulsegrid/sdk';
import type { CreateActionItemApiV1ActionItemsPostRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new ActionItemsApi(config);

  const body = {
    // ActionItemCreateRequest
    actionItemCreateRequest: ...,
  } satisfies CreateActionItemApiV1ActionItemsPostRequest;

  try {
    const data = await api.createActionItemApiV1ActionItemsPost(body);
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
| **actionItemCreateRequest** | [ActionItemCreateRequest](ActionItemCreateRequest.md) |  | |

### Return type

[**ActionItemRead**](ActionItemRead.md)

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


## deleteActionItemApiV1ActionItemsItemIdDelete

> deleteActionItemApiV1ActionItemsItemIdDelete(itemId)

Delete Action Item

### Example

```ts
import {
  Configuration,
  ActionItemsApi,
} from '@pulsegrid/sdk';
import type { DeleteActionItemApiV1ActionItemsItemIdDeleteRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new ActionItemsApi(config);

  const body = {
    // number
    itemId: 56,
  } satisfies DeleteActionItemApiV1ActionItemsItemIdDeleteRequest;

  try {
    const data = await api.deleteActionItemApiV1ActionItemsItemIdDelete(body);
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
| **itemId** | `number` |  | [Defaults to `undefined`] |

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


## getActionItemApiV1ActionItemsItemIdGet

> ActionItemRead getActionItemApiV1ActionItemsItemIdGet(itemId)

Get Action Item

### Example

```ts
import {
  Configuration,
  ActionItemsApi,
} from '@pulsegrid/sdk';
import type { GetActionItemApiV1ActionItemsItemIdGetRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new ActionItemsApi(config);

  const body = {
    // number
    itemId: 56,
  } satisfies GetActionItemApiV1ActionItemsItemIdGetRequest;

  try {
    const data = await api.getActionItemApiV1ActionItemsItemIdGet(body);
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
| **itemId** | `number` |  | [Defaults to `undefined`] |

### Return type

[**ActionItemRead**](ActionItemRead.md)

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


## listActionItemsApiV1ActionItemsGet

> Array&lt;ActionItemRead&gt; listActionItemsApiV1ActionItemsGet(status, owner, overdue)

List Action Items

### Example

```ts
import {
  Configuration,
  ActionItemsApi,
} from '@pulsegrid/sdk';
import type { ListActionItemsApiV1ActionItemsGetRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new ActionItemsApi(config);

  const body = {
    // string (optional)
    status: status_example,
    // number (optional)
    owner: 56,
    // boolean (optional)
    overdue: true,
  } satisfies ListActionItemsApiV1ActionItemsGetRequest;

  try {
    const data = await api.listActionItemsApiV1ActionItemsGet(body);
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
| **status** | `string` |  | [Optional] [Defaults to `undefined`] |
| **owner** | `number` |  | [Optional] [Defaults to `undefined`] |
| **overdue** | `boolean` |  | [Optional] [Defaults to `undefined`] |

### Return type

[**Array&lt;ActionItemRead&gt;**](ActionItemRead.md)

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


## listIncidentActionItemsApiV1IncidentsIncidentIdActionItemsGet

> Array&lt;ActionItemRead&gt; listIncidentActionItemsApiV1IncidentsIncidentIdActionItemsGet(incidentId)

List Incident Action Items

### Example

```ts
import {
  Configuration,
  ActionItemsApi,
} from '@pulsegrid/sdk';
import type { ListIncidentActionItemsApiV1IncidentsIncidentIdActionItemsGetRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new ActionItemsApi(config);

  const body = {
    // number
    incidentId: 56,
  } satisfies ListIncidentActionItemsApiV1IncidentsIncidentIdActionItemsGetRequest;

  try {
    const data = await api.listIncidentActionItemsApiV1IncidentsIncidentIdActionItemsGet(body);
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
| **incidentId** | `number` |  | [Defaults to `undefined`] |

### Return type

[**Array&lt;ActionItemRead&gt;**](ActionItemRead.md)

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


## patchActionItemApiV1ActionItemsItemIdPatch

> ActionItemRead patchActionItemApiV1ActionItemsItemIdPatch(itemId, actionItemPatchRequest)

Patch Action Item

### Example

```ts
import {
  Configuration,
  ActionItemsApi,
} from '@pulsegrid/sdk';
import type { PatchActionItemApiV1ActionItemsItemIdPatchRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new ActionItemsApi(config);

  const body = {
    // number
    itemId: 56,
    // ActionItemPatchRequest
    actionItemPatchRequest: ...,
  } satisfies PatchActionItemApiV1ActionItemsItemIdPatchRequest;

  try {
    const data = await api.patchActionItemApiV1ActionItemsItemIdPatch(body);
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
| **itemId** | `number` |  | [Defaults to `undefined`] |
| **actionItemPatchRequest** | [ActionItemPatchRequest](ActionItemPatchRequest.md) |  | |

### Return type

[**ActionItemRead**](ActionItemRead.md)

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

