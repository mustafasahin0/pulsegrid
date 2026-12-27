# CrateApiRemediationApi

All URIs are relative to *http://localhost*

| Method | HTTP request | Description |
|------------- | ------------- | -------------|
| [**createRemediationAction**](CrateApiRemediationApi.md#createremediationaction) | **POST** /api/v1/remediation-actions |  |
| [**deleteRemediationAction**](CrateApiRemediationApi.md#deleteremediationaction) | **DELETE** /api/v1/remediation-actions/{action_id} |  |
| [**getRemediationAction**](CrateApiRemediationApi.md#getremediationaction) | **GET** /api/v1/remediation-actions/{action_id} |  |
| [**listRemediationActionRuns**](CrateApiRemediationApi.md#listremediationactionruns) | **GET** /api/v1/remediation-actions/{action_id}/runs |  |
| [**listRemediationActions**](CrateApiRemediationApi.md#listremediationactions) | **GET** /api/v1/remediation-actions |  |
| [**testRemediationAction**](CrateApiRemediationApi.md#testremediationaction) | **POST** /api/v1/remediation-actions/{action_id}/test |  |
| [**updateRemediationAction**](CrateApiRemediationApi.md#updateremediationaction) | **PATCH** /api/v1/remediation-actions/{action_id} |  |



## createRemediationAction

> any createRemediationAction(body)



### Example

```ts
import {
  Configuration,
  CrateApiRemediationApi,
} from '@pulsegrid/sdk';
import type { CreateRemediationActionRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: ApiKeyHeader
    apiKey: "YOUR API KEY",
    // Configure HTTP bearer authorization: bearer_auth
    accessToken: "YOUR BEARER TOKEN",
  });
  const api = new CrateApiRemediationApi(config);

  const body = {
    // any
    body: ...,
  } satisfies CreateRemediationActionRequest;

  try {
    const data = await api.createRemediationAction(body);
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
| **body** | `any` |  | |

### Return type

**any**

### Authorization

[ApiKeyHeader](../README.md#ApiKeyHeader), [bearer_auth](../README.md#bearer_auth)

### HTTP request headers

- **Content-Type**: `application/json`
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **201** | Created action |  -  |
| **400** | Monitor not found in this organization |  -  |
| **401** | Unauthenticated |  -  |
| **403** | Requires a writer role |  -  |
| **422** | Validation error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## deleteRemediationAction

> deleteRemediationAction(actionId)



### Example

```ts
import {
  Configuration,
  CrateApiRemediationApi,
} from '@pulsegrid/sdk';
import type { DeleteRemediationActionRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: ApiKeyHeader
    apiKey: "YOUR API KEY",
    // Configure HTTP bearer authorization: bearer_auth
    accessToken: "YOUR BEARER TOKEN",
  });
  const api = new CrateApiRemediationApi(config);

  const body = {
    // number
    actionId: 56,
  } satisfies DeleteRemediationActionRequest;

  try {
    const data = await api.deleteRemediationAction(body);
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

[ApiKeyHeader](../README.md#ApiKeyHeader), [bearer_auth](../README.md#bearer_auth)

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: Not defined


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **204** | Deleted |  -  |
| **401** | Unauthenticated |  -  |
| **403** | Requires a writer role |  -  |
| **404** | Remediation action not found |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## getRemediationAction

> any getRemediationAction(actionId)



### Example

```ts
import {
  Configuration,
  CrateApiRemediationApi,
} from '@pulsegrid/sdk';
import type { GetRemediationActionRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: ApiKeyHeader
    apiKey: "YOUR API KEY",
    // Configure HTTP bearer authorization: bearer_auth
    accessToken: "YOUR BEARER TOKEN",
  });
  const api = new CrateApiRemediationApi(config);

  const body = {
    // number
    actionId: 56,
  } satisfies GetRemediationActionRequest;

  try {
    const data = await api.getRemediationAction(body);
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

**any**

### Authorization

[ApiKeyHeader](../README.md#ApiKeyHeader), [bearer_auth](../README.md#bearer_auth)

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Remediation action |  -  |
| **401** | Unauthenticated |  -  |
| **404** | Remediation action not found |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## listRemediationActionRuns

> any listRemediationActionRuns(actionId, limit)



### Example

```ts
import {
  Configuration,
  CrateApiRemediationApi,
} from '@pulsegrid/sdk';
import type { ListRemediationActionRunsRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: ApiKeyHeader
    apiKey: "YOUR API KEY",
    // Configure HTTP bearer authorization: bearer_auth
    accessToken: "YOUR BEARER TOKEN",
  });
  const api = new CrateApiRemediationApi(config);

  const body = {
    // number
    actionId: 56,
    // number | Maximum runs to return (optional)
    limit: 789,
  } satisfies ListRemediationActionRunsRequest;

  try {
    const data = await api.listRemediationActionRuns(body);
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
| **limit** | `number` | Maximum runs to return | [Optional] [Defaults to `undefined`] |

### Return type

**any**

### Authorization

[ApiKeyHeader](../README.md#ApiKeyHeader), [bearer_auth](../README.md#bearer_auth)

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Run history |  -  |
| **401** | Unauthenticated |  -  |
| **404** | Remediation action not found |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## listRemediationActions

> any listRemediationActions()



### Example

```ts
import {
  Configuration,
  CrateApiRemediationApi,
} from '@pulsegrid/sdk';
import type { ListRemediationActionsRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: ApiKeyHeader
    apiKey: "YOUR API KEY",
    // Configure HTTP bearer authorization: bearer_auth
    accessToken: "YOUR BEARER TOKEN",
  });
  const api = new CrateApiRemediationApi(config);

  try {
    const data = await api.listRemediationActions();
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

**any**

### Authorization

[ApiKeyHeader](../README.md#ApiKeyHeader), [bearer_auth](../README.md#bearer_auth)

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Remediation actions |  -  |
| **401** | Unauthenticated |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## testRemediationAction

> any testRemediationAction(actionId)



### Example

```ts
import {
  Configuration,
  CrateApiRemediationApi,
} from '@pulsegrid/sdk';
import type { TestRemediationActionRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: ApiKeyHeader
    apiKey: "YOUR API KEY",
    // Configure HTTP bearer authorization: bearer_auth
    accessToken: "YOUR BEARER TOKEN",
  });
  const api = new CrateApiRemediationApi(config);

  const body = {
    // number
    actionId: 56,
  } satisfies TestRemediationActionRequest;

  try {
    const data = await api.testRemediationAction(body);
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

**any**

### Authorization

[ApiKeyHeader](../README.md#ApiKeyHeader), [bearer_auth](../README.md#bearer_auth)

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Test result |  -  |
| **401** | Unauthenticated |  -  |
| **403** | Requires a writer role |  -  |
| **404** | Remediation action not found |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## updateRemediationAction

> any updateRemediationAction(actionId, body)



### Example

```ts
import {
  Configuration,
  CrateApiRemediationApi,
} from '@pulsegrid/sdk';
import type { UpdateRemediationActionRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: ApiKeyHeader
    apiKey: "YOUR API KEY",
    // Configure HTTP bearer authorization: bearer_auth
    accessToken: "YOUR BEARER TOKEN",
  });
  const api = new CrateApiRemediationApi(config);

  const body = {
    // number
    actionId: 56,
    // any
    body: ...,
  } satisfies UpdateRemediationActionRequest;

  try {
    const data = await api.updateRemediationAction(body);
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
| **body** | `any` |  | |

### Return type

**any**

### Authorization

[ApiKeyHeader](../README.md#ApiKeyHeader), [bearer_auth](../README.md#bearer_auth)

### HTTP request headers

- **Content-Type**: `application/json`
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Updated action |  -  |
| **401** | Unauthenticated |  -  |
| **403** | Requires a writer role |  -  |
| **404** | Remediation action not found |  -  |
| **422** | Validation error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)

