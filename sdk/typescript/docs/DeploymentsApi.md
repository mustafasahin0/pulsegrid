# DeploymentsApi

All URIs are relative to *http://localhost*

| Method | HTTP request | Description |
|------------- | ------------- | -------------|
| [**correlateDeploymentsApiV1DeploymentsCorrelateIncidentIdGet**](DeploymentsApi.md#correlatedeploymentsapiv1deploymentscorrelateincidentidget) | **GET** /api/v1/deployments/correlate/{incident_id} | Correlate Deployments |
| [**createDeploymentApiV1DeploymentsPost**](DeploymentsApi.md#createdeploymentapiv1deploymentspost) | **POST** /api/v1/deployments | Create Deployment |
| [**deleteDeploymentApiV1DeploymentsDeploymentIdDelete**](DeploymentsApi.md#deletedeploymentapiv1deploymentsdeploymentiddelete) | **DELETE** /api/v1/deployments/{deployment_id} | Delete Deployment |
| [**getDeploymentApiV1DeploymentsDeploymentIdGet**](DeploymentsApi.md#getdeploymentapiv1deploymentsdeploymentidget) | **GET** /api/v1/deployments/{deployment_id} | Get Deployment |
| [**listDeploymentsApiV1DeploymentsGet**](DeploymentsApi.md#listdeploymentsapiv1deploymentsget) | **GET** /api/v1/deployments | List Deployments |
| [**updateDeploymentApiV1DeploymentsDeploymentIdPatch**](DeploymentsApi.md#updatedeploymentapiv1deploymentsdeploymentidpatch) | **PATCH** /api/v1/deployments/{deployment_id} | Update Deployment |



## correlateDeploymentsApiV1DeploymentsCorrelateIncidentIdGet

> DeploymentCorrelateResponse correlateDeploymentsApiV1DeploymentsCorrelateIncidentIdGet(incidentId, windowMinutes)

Correlate Deployments

Deployments that landed within the window before an incident.  NOTE: declared before &#x60;&#x60;/{deployment_id}&#x60;&#x60; so FastAPI matches the literal &#x60;&#x60;correlate&#x60;&#x60; segment first (an int path converter would otherwise swallow it and 422).  The window is &#x60;&#x60;[incident.started_at - window_minutes, incident.started_at]&#x60;&#x60; — deployments after the incident started are not \&quot;before\&quot; it. When the incident\&#39;s monitor is linked to catalog services, results narrow to those services\&#39; deployments plus org-wide (service-less) ones; an incident without a monitor (e.g. heartbeat) sees the whole org\&#39;s window.

### Example

```ts
import {
  Configuration,
  DeploymentsApi,
} from '@pulsegrid/sdk';
import type { CorrelateDeploymentsApiV1DeploymentsCorrelateIncidentIdGetRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new DeploymentsApi(config);

  const body = {
    // number
    incidentId: 56,
    // number (optional)
    windowMinutes: 56,
  } satisfies CorrelateDeploymentsApiV1DeploymentsCorrelateIncidentIdGetRequest;

  try {
    const data = await api.correlateDeploymentsApiV1DeploymentsCorrelateIncidentIdGet(body);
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
| **windowMinutes** | `number` |  | [Optional] [Defaults to `60`] |

### Return type

[**DeploymentCorrelateResponse**](DeploymentCorrelateResponse.md)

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


## createDeploymentApiV1DeploymentsPost

> DeploymentRead createDeploymentApiV1DeploymentsPost(deploymentCreateRequest)

Create Deployment

### Example

```ts
import {
  Configuration,
  DeploymentsApi,
} from '@pulsegrid/sdk';
import type { CreateDeploymentApiV1DeploymentsPostRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new DeploymentsApi(config);

  const body = {
    // DeploymentCreateRequest
    deploymentCreateRequest: ...,
  } satisfies CreateDeploymentApiV1DeploymentsPostRequest;

  try {
    const data = await api.createDeploymentApiV1DeploymentsPost(body);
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
| **deploymentCreateRequest** | [DeploymentCreateRequest](DeploymentCreateRequest.md) |  | |

### Return type

[**DeploymentRead**](DeploymentRead.md)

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


## deleteDeploymentApiV1DeploymentsDeploymentIdDelete

> deleteDeploymentApiV1DeploymentsDeploymentIdDelete(deploymentId)

Delete Deployment

### Example

```ts
import {
  Configuration,
  DeploymentsApi,
} from '@pulsegrid/sdk';
import type { DeleteDeploymentApiV1DeploymentsDeploymentIdDeleteRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new DeploymentsApi(config);

  const body = {
    // number
    deploymentId: 56,
  } satisfies DeleteDeploymentApiV1DeploymentsDeploymentIdDeleteRequest;

  try {
    const data = await api.deleteDeploymentApiV1DeploymentsDeploymentIdDelete(body);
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
| **deploymentId** | `number` |  | [Defaults to `undefined`] |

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


## getDeploymentApiV1DeploymentsDeploymentIdGet

> DeploymentRead getDeploymentApiV1DeploymentsDeploymentIdGet(deploymentId)

Get Deployment

### Example

```ts
import {
  Configuration,
  DeploymentsApi,
} from '@pulsegrid/sdk';
import type { GetDeploymentApiV1DeploymentsDeploymentIdGetRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new DeploymentsApi(config);

  const body = {
    // number
    deploymentId: 56,
  } satisfies GetDeploymentApiV1DeploymentsDeploymentIdGetRequest;

  try {
    const data = await api.getDeploymentApiV1DeploymentsDeploymentIdGet(body);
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
| **deploymentId** | `number` |  | [Defaults to `undefined`] |

### Return type

[**DeploymentRead**](DeploymentRead.md)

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


## listDeploymentsApiV1DeploymentsGet

> Array&lt;DeploymentRead&gt; listDeploymentsApiV1DeploymentsGet(environment, serviceId)

List Deployments

The deployment timeline — newest first, filterable by environment and service.

### Example

```ts
import {
  Configuration,
  DeploymentsApi,
} from '@pulsegrid/sdk';
import type { ListDeploymentsApiV1DeploymentsGetRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new DeploymentsApi(config);

  const body = {
    // string (optional)
    environment: environment_example,
    // number (optional)
    serviceId: 56,
  } satisfies ListDeploymentsApiV1DeploymentsGetRequest;

  try {
    const data = await api.listDeploymentsApiV1DeploymentsGet(body);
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
| **environment** | `string` |  | [Optional] [Defaults to `undefined`] |
| **serviceId** | `number` |  | [Optional] [Defaults to `undefined`] |

### Return type

[**Array&lt;DeploymentRead&gt;**](DeploymentRead.md)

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


## updateDeploymentApiV1DeploymentsDeploymentIdPatch

> DeploymentRead updateDeploymentApiV1DeploymentsDeploymentIdPatch(deploymentId, deploymentPatchRequest)

Update Deployment

### Example

```ts
import {
  Configuration,
  DeploymentsApi,
} from '@pulsegrid/sdk';
import type { UpdateDeploymentApiV1DeploymentsDeploymentIdPatchRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new DeploymentsApi(config);

  const body = {
    // number
    deploymentId: 56,
    // DeploymentPatchRequest
    deploymentPatchRequest: ...,
  } satisfies UpdateDeploymentApiV1DeploymentsDeploymentIdPatchRequest;

  try {
    const data = await api.updateDeploymentApiV1DeploymentsDeploymentIdPatch(body);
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
| **deploymentId** | `number` |  | [Defaults to `undefined`] |
| **deploymentPatchRequest** | [DeploymentPatchRequest](DeploymentPatchRequest.md) |  | |

### Return type

[**DeploymentRead**](DeploymentRead.md)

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

