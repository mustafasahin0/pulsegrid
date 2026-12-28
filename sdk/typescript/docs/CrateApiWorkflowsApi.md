# CrateApiWorkflowsApi

All URIs are relative to *http://localhost*

| Method | HTTP request | Description |
|------------- | ------------- | -------------|
| [**createWorkflow**](CrateApiWorkflowsApi.md#createworkflow) | **POST** /api/v1/workflows |  |
| [**deleteWorkflow**](CrateApiWorkflowsApi.md#deleteworkflow) | **DELETE** /api/v1/workflows/{workflow_id} |  |
| [**getWorkflow**](CrateApiWorkflowsApi.md#getworkflow) | **GET** /api/v1/workflows/{workflow_id} |  |
| [**listWorkflowRuns**](CrateApiWorkflowsApi.md#listworkflowruns) | **GET** /api/v1/workflows/{workflow_id}/runs |  |
| [**listWorkflows**](CrateApiWorkflowsApi.md#listworkflows) | **GET** /api/v1/workflows |  |
| [**runWorkflowNow**](CrateApiWorkflowsApi.md#runworkflownow) | **POST** /api/v1/workflows/{workflow_id}/run-now |  |
| [**updateWorkflow**](CrateApiWorkflowsApi.md#updateworkflow) | **PATCH** /api/v1/workflows/{workflow_id} |  |



## createWorkflow

> any createWorkflow(body)



### Example

```ts
import {
  Configuration,
  CrateApiWorkflowsApi,
} from '@pulsegrid/sdk';
import type { CreateWorkflowRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: ApiKeyHeader
    apiKey: "YOUR API KEY",
    // Configure HTTP bearer authorization: bearer_auth
    accessToken: "YOUR BEARER TOKEN",
  });
  const api = new CrateApiWorkflowsApi(config);

  const body = {
    // any
    body: ...,
  } satisfies CreateWorkflowRequest;

  try {
    const data = await api.createWorkflow(body);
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
| **201** | Created workflow |  -  |
| **401** | Unauthenticated |  -  |
| **403** | Requires a writer role |  -  |
| **410** | Workflows are deprecated and read-only; use AI-generated workflow definitions |  -  |
| **422** | Validation error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## deleteWorkflow

> deleteWorkflow(workflowId)



### Example

```ts
import {
  Configuration,
  CrateApiWorkflowsApi,
} from '@pulsegrid/sdk';
import type { DeleteWorkflowRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: ApiKeyHeader
    apiKey: "YOUR API KEY",
    // Configure HTTP bearer authorization: bearer_auth
    accessToken: "YOUR BEARER TOKEN",
  });
  const api = new CrateApiWorkflowsApi(config);

  const body = {
    // number
    workflowId: 56,
  } satisfies DeleteWorkflowRequest;

  try {
    const data = await api.deleteWorkflow(body);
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
| **workflowId** | `number` |  | [Defaults to `undefined`] |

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
| **404** | Workflow not found |  -  |
| **410** | Workflows are deprecated and read-only; use AI-generated workflow definitions |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## getWorkflow

> any getWorkflow(workflowId)



### Example

```ts
import {
  Configuration,
  CrateApiWorkflowsApi,
} from '@pulsegrid/sdk';
import type { GetWorkflowRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: ApiKeyHeader
    apiKey: "YOUR API KEY",
    // Configure HTTP bearer authorization: bearer_auth
    accessToken: "YOUR BEARER TOKEN",
  });
  const api = new CrateApiWorkflowsApi(config);

  const body = {
    // number
    workflowId: 56,
  } satisfies GetWorkflowRequest;

  try {
    const data = await api.getWorkflow(body);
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
| **workflowId** | `number` |  | [Defaults to `undefined`] |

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
| **200** | Workflow |  -  |
| **401** | Unauthenticated |  -  |
| **404** | Workflow not found |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## listWorkflowRuns

> any listWorkflowRuns(workflowId, limit)



### Example

```ts
import {
  Configuration,
  CrateApiWorkflowsApi,
} from '@pulsegrid/sdk';
import type { ListWorkflowRunsRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: ApiKeyHeader
    apiKey: "YOUR API KEY",
    // Configure HTTP bearer authorization: bearer_auth
    accessToken: "YOUR BEARER TOKEN",
  });
  const api = new CrateApiWorkflowsApi(config);

  const body = {
    // number
    workflowId: 56,
    // number | Maximum runs to return (optional)
    limit: 789,
  } satisfies ListWorkflowRunsRequest;

  try {
    const data = await api.listWorkflowRuns(body);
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
| **workflowId** | `number` |  | [Defaults to `undefined`] |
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
| **404** | Workflow not found |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## listWorkflows

> any listWorkflows()



### Example

```ts
import {
  Configuration,
  CrateApiWorkflowsApi,
} from '@pulsegrid/sdk';
import type { ListWorkflowsRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: ApiKeyHeader
    apiKey: "YOUR API KEY",
    // Configure HTTP bearer authorization: bearer_auth
    accessToken: "YOUR BEARER TOKEN",
  });
  const api = new CrateApiWorkflowsApi(config);

  try {
    const data = await api.listWorkflows();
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
| **200** | Workflows |  -  |
| **401** | Unauthenticated |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## runWorkflowNow

> any runWorkflowNow(workflowId)



### Example

```ts
import {
  Configuration,
  CrateApiWorkflowsApi,
} from '@pulsegrid/sdk';
import type { RunWorkflowNowRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: ApiKeyHeader
    apiKey: "YOUR API KEY",
    // Configure HTTP bearer authorization: bearer_auth
    accessToken: "YOUR BEARER TOKEN",
  });
  const api = new CrateApiWorkflowsApi(config);

  const body = {
    // number
    workflowId: 56,
  } satisfies RunWorkflowNowRequest;

  try {
    const data = await api.runWorkflowNow(body);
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
| **workflowId** | `number` |  | [Defaults to `undefined`] |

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
| **200** | Run result |  -  |
| **401** | Unauthenticated |  -  |
| **403** | Requires a writer role |  -  |
| **404** | Workflow not found |  -  |
| **410** | Workflows are deprecated and read-only; use AI-generated workflow definitions |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## updateWorkflow

> any updateWorkflow(workflowId, body)



### Example

```ts
import {
  Configuration,
  CrateApiWorkflowsApi,
} from '@pulsegrid/sdk';
import type { UpdateWorkflowRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: ApiKeyHeader
    apiKey: "YOUR API KEY",
    // Configure HTTP bearer authorization: bearer_auth
    accessToken: "YOUR BEARER TOKEN",
  });
  const api = new CrateApiWorkflowsApi(config);

  const body = {
    // number
    workflowId: 56,
    // any
    body: ...,
  } satisfies UpdateWorkflowRequest;

  try {
    const data = await api.updateWorkflow(body);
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
| **workflowId** | `number` |  | [Defaults to `undefined`] |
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
| **200** | Updated workflow |  -  |
| **401** | Unauthenticated |  -  |
| **403** | Requires a writer role |  -  |
| **404** | Workflow not found |  -  |
| **410** | Workflows are deprecated and read-only; use AI-generated workflow definitions |  -  |
| **422** | Validation error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)

