# WorkflowsApi

All URIs are relative to *http://localhost*

| Method | HTTP request | Description |
|------------- | ------------- | -------------|
| [**createWorkflowApiV1WorkflowsPost**](WorkflowsApi.md#createworkflowapiv1workflowspost) | **POST** /api/v1/workflows | Create Workflow |
| [**deleteWorkflowApiV1WorkflowsWorkflowIdDelete**](WorkflowsApi.md#deleteworkflowapiv1workflowsworkflowiddelete) | **DELETE** /api/v1/workflows/{workflow_id} | Delete Workflow |
| [**listWorkflowRunsApiV1WorkflowsWorkflowIdRunsGet**](WorkflowsApi.md#listworkflowrunsapiv1workflowsworkflowidrunsget) | **GET** /api/v1/workflows/{workflow_id}/runs | List Workflow Runs |
| [**listWorkflowsApiV1WorkflowsGet**](WorkflowsApi.md#listworkflowsapiv1workflowsget) | **GET** /api/v1/workflows | List Workflows |
| [**runWorkflowNowApiV1WorkflowsWorkflowIdRunNowPost**](WorkflowsApi.md#runworkflownowapiv1workflowsworkflowidrunnowpost) | **POST** /api/v1/workflows/{workflow_id}/run-now | Run Workflow Now |
| [**updateWorkflowApiV1WorkflowsWorkflowIdPatch**](WorkflowsApi.md#updateworkflowapiv1workflowsworkflowidpatch) | **PATCH** /api/v1/workflows/{workflow_id} | Update Workflow |



## createWorkflowApiV1WorkflowsPost

> SyntheticWorkflowRead createWorkflowApiV1WorkflowsPost(syntheticWorkflowCreateRequest)

Create Workflow

### Example

```ts
import {
  Configuration,
  WorkflowsApi,
} from '@pulsegrid/sdk';
import type { CreateWorkflowApiV1WorkflowsPostRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new WorkflowsApi(config);

  const body = {
    // SyntheticWorkflowCreateRequest
    syntheticWorkflowCreateRequest: ...,
  } satisfies CreateWorkflowApiV1WorkflowsPostRequest;

  try {
    const data = await api.createWorkflowApiV1WorkflowsPost(body);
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
| **syntheticWorkflowCreateRequest** | [SyntheticWorkflowCreateRequest](SyntheticWorkflowCreateRequest.md) |  | |

### Return type

[**SyntheticWorkflowRead**](SyntheticWorkflowRead.md)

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


## deleteWorkflowApiV1WorkflowsWorkflowIdDelete

> deleteWorkflowApiV1WorkflowsWorkflowIdDelete(workflowId)

Delete Workflow

### Example

```ts
import {
  Configuration,
  WorkflowsApi,
} from '@pulsegrid/sdk';
import type { DeleteWorkflowApiV1WorkflowsWorkflowIdDeleteRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new WorkflowsApi(config);

  const body = {
    // number
    workflowId: 56,
  } satisfies DeleteWorkflowApiV1WorkflowsWorkflowIdDeleteRequest;

  try {
    const data = await api.deleteWorkflowApiV1WorkflowsWorkflowIdDelete(body);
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


## listWorkflowRunsApiV1WorkflowsWorkflowIdRunsGet

> Array&lt;SyntheticRunRead&gt; listWorkflowRunsApiV1WorkflowsWorkflowIdRunsGet(workflowId, limit)

List Workflow Runs

Recent runs for *workflow_id*, newest first (drives the history drawer).

### Example

```ts
import {
  Configuration,
  WorkflowsApi,
} from '@pulsegrid/sdk';
import type { ListWorkflowRunsApiV1WorkflowsWorkflowIdRunsGetRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new WorkflowsApi(config);

  const body = {
    // number
    workflowId: 56,
    // number (optional)
    limit: 56,
  } satisfies ListWorkflowRunsApiV1WorkflowsWorkflowIdRunsGetRequest;

  try {
    const data = await api.listWorkflowRunsApiV1WorkflowsWorkflowIdRunsGet(body);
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
| **limit** | `number` |  | [Optional] [Defaults to `20`] |

### Return type

[**Array&lt;SyntheticRunRead&gt;**](SyntheticRunRead.md)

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


## listWorkflowsApiV1WorkflowsGet

> Array&lt;SyntheticWorkflowRead&gt; listWorkflowsApiV1WorkflowsGet()

List Workflows

The org\&#39;s workflows — member-facing read.  Issue #113: step header/body credentials are masked for everyone but a human writer role; a write-scoped API key\&#39;s synthetic admin membership is masked too.

### Example

```ts
import {
  Configuration,
  WorkflowsApi,
} from '@pulsegrid/sdk';
import type { ListWorkflowsApiV1WorkflowsGetRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new WorkflowsApi(config);

  try {
    const data = await api.listWorkflowsApiV1WorkflowsGet();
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

[**Array&lt;SyntheticWorkflowRead&gt;**](SyntheticWorkflowRead.md)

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


## runWorkflowNowApiV1WorkflowsWorkflowIdRunNowPost

> SyntheticRunRead runWorkflowNowApiV1WorkflowsWorkflowIdRunNowPost(workflowId)

Run Workflow Now

Execute the workflow immediately and persist the run.  Same runner and persistence rules as the worker\&#39;s scheduled sweep; the response carries the per-step results for instant feedback.

### Example

```ts
import {
  Configuration,
  WorkflowsApi,
} from '@pulsegrid/sdk';
import type { RunWorkflowNowApiV1WorkflowsWorkflowIdRunNowPostRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new WorkflowsApi(config);

  const body = {
    // number
    workflowId: 56,
  } satisfies RunWorkflowNowApiV1WorkflowsWorkflowIdRunNowPostRequest;

  try {
    const data = await api.runWorkflowNowApiV1WorkflowsWorkflowIdRunNowPost(body);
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

[**SyntheticRunRead**](SyntheticRunRead.md)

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


## updateWorkflowApiV1WorkflowsWorkflowIdPatch

> SyntheticWorkflowRead updateWorkflowApiV1WorkflowsWorkflowIdPatch(workflowId, syntheticWorkflowUpdateRequest)

Update Workflow

### Example

```ts
import {
  Configuration,
  WorkflowsApi,
} from '@pulsegrid/sdk';
import type { UpdateWorkflowApiV1WorkflowsWorkflowIdPatchRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new WorkflowsApi(config);

  const body = {
    // number
    workflowId: 56,
    // SyntheticWorkflowUpdateRequest
    syntheticWorkflowUpdateRequest: ...,
  } satisfies UpdateWorkflowApiV1WorkflowsWorkflowIdPatchRequest;

  try {
    const data = await api.updateWorkflowApiV1WorkflowsWorkflowIdPatch(body);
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
| **syntheticWorkflowUpdateRequest** | [SyntheticWorkflowUpdateRequest](SyntheticWorkflowUpdateRequest.md) |  | |

### Return type

[**SyntheticWorkflowRead**](SyntheticWorkflowRead.md)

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

