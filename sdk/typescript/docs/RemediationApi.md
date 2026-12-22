# RemediationApi

All URIs are relative to *http://localhost*

| Method | HTTP request | Description |
|------------- | ------------- | -------------|
| [**createActionApiV1RemediationActionsPost**](RemediationApi.md#createactionapiv1remediationactionspost) | **POST** /api/v1/remediation-actions | Create Action |
| [**deleteActionApiV1RemediationActionsActionIdDelete**](RemediationApi.md#deleteactionapiv1remediationactionsactioniddelete) | **DELETE** /api/v1/remediation-actions/{action_id} | Delete Action |
| [**getActionApiV1RemediationActionsActionIdGet**](RemediationApi.md#getactionapiv1remediationactionsactionidget) | **GET** /api/v1/remediation-actions/{action_id} | Get Action |
| [**listActionsApiV1RemediationActionsGet**](RemediationApi.md#listactionsapiv1remediationactionsget) | **GET** /api/v1/remediation-actions | List Actions |
| [**listRunsApiV1RemediationActionsActionIdRunsGet**](RemediationApi.md#listrunsapiv1remediationactionsactionidrunsget) | **GET** /api/v1/remediation-actions/{action_id}/runs | List Runs |
| [**testActionApiV1RemediationActionsActionIdTestPost**](RemediationApi.md#testactionapiv1remediationactionsactionidtestpost) | **POST** /api/v1/remediation-actions/{action_id}/test | Test Action |
| [**updateActionApiV1RemediationActionsActionIdPatch**](RemediationApi.md#updateactionapiv1remediationactionsactionidpatch) | **PATCH** /api/v1/remediation-actions/{action_id} | Update Action |



## createActionApiV1RemediationActionsPost

> RemediationActionRead createActionApiV1RemediationActionsPost(remediationActionCreateRequest)

Create Action

### Example

```ts
import {
  Configuration,
  RemediationApi,
} from '@pulsegrid/sdk';
import type { CreateActionApiV1RemediationActionsPostRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new RemediationApi(config);

  const body = {
    // RemediationActionCreateRequest
    remediationActionCreateRequest: ...,
  } satisfies CreateActionApiV1RemediationActionsPostRequest;

  try {
    const data = await api.createActionApiV1RemediationActionsPost(body);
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
| **remediationActionCreateRequest** | [RemediationActionCreateRequest](RemediationActionCreateRequest.md) |  | |

### Return type

[**RemediationActionRead**](RemediationActionRead.md)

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


## deleteActionApiV1RemediationActionsActionIdDelete

> deleteActionApiV1RemediationActionsActionIdDelete(actionId)

Delete Action

### Example

```ts
import {
  Configuration,
  RemediationApi,
} from '@pulsegrid/sdk';
import type { DeleteActionApiV1RemediationActionsActionIdDeleteRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new RemediationApi(config);

  const body = {
    // number
    actionId: 56,
  } satisfies DeleteActionApiV1RemediationActionsActionIdDeleteRequest;

  try {
    const data = await api.deleteActionApiV1RemediationActionsActionIdDelete(body);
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
| **actionId** | `number` |  | [Defaults to `undefined`] |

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


## getActionApiV1RemediationActionsActionIdGet

> RemediationActionRead getActionApiV1RemediationActionsActionIdGet(actionId)

Get Action

Member-facing read — headers (#70) and url (#234) masked for non-writers (API keys of either scope included).

### Example

```ts
import {
  Configuration,
  RemediationApi,
} from '@pulsegrid/sdk';
import type { GetActionApiV1RemediationActionsActionIdGetRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new RemediationApi(config);

  const body = {
    // number
    actionId: 56,
  } satisfies GetActionApiV1RemediationActionsActionIdGetRequest;

  try {
    const data = await api.getActionApiV1RemediationActionsActionIdGet(body);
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
| **actionId** | `number` |  | [Defaults to `undefined`] |

### Return type

[**RemediationActionRead**](RemediationActionRead.md)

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


## listActionsApiV1RemediationActionsGet

> Array&lt;RemediationActionRead&gt; listActionsApiV1RemediationActionsGet()

List Actions

### Example

```ts
import {
  Configuration,
  RemediationApi,
} from '@pulsegrid/sdk';
import type { ListActionsApiV1RemediationActionsGetRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new RemediationApi(config);

  try {
    const data = await api.listActionsApiV1RemediationActionsGet();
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

[**Array&lt;RemediationActionRead&gt;**](RemediationActionRead.md)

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


## listRunsApiV1RemediationActionsActionIdRunsGet

> Array&lt;RemediationRunRead&gt; listRunsApiV1RemediationActionsActionIdRunsGet(actionId, limit)

List Runs

### Example

```ts
import {
  Configuration,
  RemediationApi,
} from '@pulsegrid/sdk';
import type { ListRunsApiV1RemediationActionsActionIdRunsGetRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new RemediationApi(config);

  const body = {
    // number
    actionId: 56,
    // number (optional)
    limit: 56,
  } satisfies ListRunsApiV1RemediationActionsActionIdRunsGetRequest;

  try {
    const data = await api.listRunsApiV1RemediationActionsActionIdRunsGet(body);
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
| **actionId** | `number` |  | [Defaults to `undefined`] |
| **limit** | `number` |  | [Optional] [Defaults to `50`] |

### Return type

[**Array&lt;RemediationRunRead&gt;**](RemediationRunRead.md)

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


## testActionApiV1RemediationActionsActionIdTestPost

> RemediationTestResult testActionApiV1RemediationActionsActionIdTestPost(actionId)

Test Action

### Example

```ts
import {
  Configuration,
  RemediationApi,
} from '@pulsegrid/sdk';
import type { TestActionApiV1RemediationActionsActionIdTestPostRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new RemediationApi(config);

  const body = {
    // number
    actionId: 56,
  } satisfies TestActionApiV1RemediationActionsActionIdTestPostRequest;

  try {
    const data = await api.testActionApiV1RemediationActionsActionIdTestPost(body);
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
| **actionId** | `number` |  | [Defaults to `undefined`] |

### Return type

[**RemediationTestResult**](RemediationTestResult.md)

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


## updateActionApiV1RemediationActionsActionIdPatch

> RemediationActionRead updateActionApiV1RemediationActionsActionIdPatch(actionId, remediationActionPatchRequest)

Update Action

### Example

```ts
import {
  Configuration,
  RemediationApi,
} from '@pulsegrid/sdk';
import type { UpdateActionApiV1RemediationActionsActionIdPatchRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new RemediationApi(config);

  const body = {
    // number
    actionId: 56,
    // RemediationActionPatchRequest
    remediationActionPatchRequest: ...,
  } satisfies UpdateActionApiV1RemediationActionsActionIdPatchRequest;

  try {
    const data = await api.updateActionApiV1RemediationActionsActionIdPatch(body);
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
| **actionId** | `number` |  | [Defaults to `undefined`] |
| **remediationActionPatchRequest** | [RemediationActionPatchRequest](RemediationActionPatchRequest.md) |  | |

### Return type

[**RemediationActionRead**](RemediationActionRead.md)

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

