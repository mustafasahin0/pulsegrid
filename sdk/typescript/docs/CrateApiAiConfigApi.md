# CrateApiAiConfigApi

All URIs are relative to *http://localhost*

| Method | HTTP request | Description |
|------------- | ------------- | -------------|
| [**applyAiConfigDiff**](CrateApiAiConfigApi.md#applyaiconfigdiff) | **POST** /api/v1/ai-config/diffs/{id}/apply |  |
| [**approveAiCluster**](CrateApiAiConfigApi.md#approveaicluster) | **POST** /api/v1/ai-config/clusters/{id}/approve |  |
| [**costExplanation**](CrateApiAiConfigApi.md#costexplanation) | **GET** /api/v1/ai-config/explanations/cost |  |
| [**createAiConfigDiff**](CrateApiAiConfigApi.md#createaiconfigdiff) | **POST** /api/v1/ai-config/diffs |  |
| [**discardAiCluster**](CrateApiAiConfigApi.md#discardaicluster) | **POST** /api/v1/ai-config/clusters/{id}/discard |  |
| [**discardAiConfigDiff**](CrateApiAiConfigApi.md#discardaiconfigdiff) | **POST** /api/v1/ai-config/diffs/{id}/discard |  |
| [**getAiConfigDiff**](CrateApiAiConfigApi.md#getaiconfigdiff) | **GET** /api/v1/ai-config/diffs/{id} |  |
| [**proposeAiClusters**](CrateApiAiConfigApi.md#proposeaiclusters) | **POST** /api/v1/ai-config/clusters/propose |  |
| [**sloExplanation**](CrateApiAiConfigApi.md#sloexplanation) | **GET** /api/v1/ai-config/explanations/slo/{slo_id} |  |



## applyAiConfigDiff

> AiConfigDiffRead applyAiConfigDiff(id)



### Example

```ts
import {
  Configuration,
  CrateApiAiConfigApi,
} from '@pulsegrid/sdk';
import type { ApplyAiConfigDiffRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: ApiKeyHeader
    apiKey: "YOUR API KEY",
    // Configure HTTP bearer authorization: bearer_auth
    accessToken: "YOUR BEARER TOKEN",
  });
  const api = new CrateApiAiConfigApi(config);

  const body = {
    // number
    id: 56,
  } satisfies ApplyAiConfigDiffRequest;

  try {
    const data = await api.applyAiConfigDiff(body);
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
| **id** | `number` |  | [Defaults to `undefined`] |

### Return type

[**AiConfigDiffRead**](AiConfigDiffRead.md)

### Authorization

[ApiKeyHeader](../README.md#ApiKeyHeader), [bearer_auth](../README.md#bearer_auth)

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Apply an AI config diff |  -  |
| **401** | Unauthorized |  -  |
| **403** | Requires writer role |  -  |
| **409** | Proposal already applied, discarded, or expired |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## approveAiCluster

> AiClusterProposalRead approveAiCluster(id)



### Example

```ts
import {
  Configuration,
  CrateApiAiConfigApi,
} from '@pulsegrid/sdk';
import type { ApproveAiClusterRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: ApiKeyHeader
    apiKey: "YOUR API KEY",
    // Configure HTTP bearer authorization: bearer_auth
    accessToken: "YOUR BEARER TOKEN",
  });
  const api = new CrateApiAiConfigApi(config);

  const body = {
    // number
    id: 56,
  } satisfies ApproveAiClusterRequest;

  try {
    const data = await api.approveAiCluster(body);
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
| **id** | `number` |  | [Defaults to `undefined`] |

### Return type

[**AiClusterProposalRead**](AiClusterProposalRead.md)

### Authorization

[ApiKeyHeader](../README.md#ApiKeyHeader), [bearer_auth](../README.md#bearer_auth)

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Approve and create services from a cluster proposal |  -  |
| **401** | Unauthorized |  -  |
| **403** | Requires owner or admin role |  -  |
| **404** | Resource not found |  -  |
| **409** | Proposal already approved, discarded, or expired |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## costExplanation

> AiExplanationRead costExplanation(days)



### Example

```ts
import {
  Configuration,
  CrateApiAiConfigApi,
} from '@pulsegrid/sdk';
import type { CostExplanationRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: ApiKeyHeader
    apiKey: "YOUR API KEY",
    // Configure HTTP bearer authorization: bearer_auth
    accessToken: "YOUR BEARER TOKEN",
  });
  const api = new CrateApiAiConfigApi(config);

  const body = {
    // number (optional)
    days: 789,
  } satisfies CostExplanationRequest;

  try {
    const data = await api.costExplanation(body);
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
| **days** | `number` |  | [Optional] [Defaults to `undefined`] |

### Return type

[**AiExplanationRead**](AiExplanationRead.md)

### Authorization

[ApiKeyHeader](../README.md#ApiKeyHeader), [bearer_auth](../README.md#bearer_auth)

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | AI explanation of downtime cost impact |  -  |
| **401** | Unauthorized |  -  |
| **422** | Validation error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## createAiConfigDiff

> AiConfigDiffRead createAiConfigDiff(body)



### Example

```ts
import {
  Configuration,
  CrateApiAiConfigApi,
} from '@pulsegrid/sdk';
import type { CreateAiConfigDiffRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: ApiKeyHeader
    apiKey: "YOUR API KEY",
    // Configure HTTP bearer authorization: bearer_auth
    accessToken: "YOUR BEARER TOKEN",
  });
  const api = new CrateApiAiConfigApi(config);

  const body = {
    // any | AiConfigDiffCreateRequest
    body: ...,
  } satisfies CreateAiConfigDiffRequest;

  try {
    const data = await api.createAiConfigDiff(body);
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
| **body** | `any` | AiConfigDiffCreateRequest | |

### Return type

[**AiConfigDiffRead**](AiConfigDiffRead.md)

### Authorization

[ApiKeyHeader](../README.md#ApiKeyHeader), [bearer_auth](../README.md#bearer_auth)

### HTTP request headers

- **Content-Type**: `application/json`
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **201** | Propose an AI config diff |  -  |
| **401** | Unauthorized |  -  |
| **403** | Requires writer role |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## discardAiCluster

> AiClusterProposalRead discardAiCluster(id)



### Example

```ts
import {
  Configuration,
  CrateApiAiConfigApi,
} from '@pulsegrid/sdk';
import type { DiscardAiClusterRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: ApiKeyHeader
    apiKey: "YOUR API KEY",
    // Configure HTTP bearer authorization: bearer_auth
    accessToken: "YOUR BEARER TOKEN",
  });
  const api = new CrateApiAiConfigApi(config);

  const body = {
    // number
    id: 56,
  } satisfies DiscardAiClusterRequest;

  try {
    const data = await api.discardAiCluster(body);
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
| **id** | `number` |  | [Defaults to `undefined`] |

### Return type

[**AiClusterProposalRead**](AiClusterProposalRead.md)

### Authorization

[ApiKeyHeader](../README.md#ApiKeyHeader), [bearer_auth](../README.md#bearer_auth)

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Discard a cluster proposal |  -  |
| **401** | Unauthorized |  -  |
| **403** | Requires writer role |  -  |
| **404** | Resource not found |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## discardAiConfigDiff

> AiConfigDiffRead discardAiConfigDiff(id)



### Example

```ts
import {
  Configuration,
  CrateApiAiConfigApi,
} from '@pulsegrid/sdk';
import type { DiscardAiConfigDiffRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: ApiKeyHeader
    apiKey: "YOUR API KEY",
    // Configure HTTP bearer authorization: bearer_auth
    accessToken: "YOUR BEARER TOKEN",
  });
  const api = new CrateApiAiConfigApi(config);

  const body = {
    // number
    id: 56,
  } satisfies DiscardAiConfigDiffRequest;

  try {
    const data = await api.discardAiConfigDiff(body);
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
| **id** | `number` |  | [Defaults to `undefined`] |

### Return type

[**AiConfigDiffRead**](AiConfigDiffRead.md)

### Authorization

[ApiKeyHeader](../README.md#ApiKeyHeader), [bearer_auth](../README.md#bearer_auth)

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Discard an AI config diff |  -  |
| **401** | Unauthorized |  -  |
| **403** | Requires writer role |  -  |
| **404** | Resource not found |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## getAiConfigDiff

> AiConfigDiffRead getAiConfigDiff(id)



### Example

```ts
import {
  Configuration,
  CrateApiAiConfigApi,
} from '@pulsegrid/sdk';
import type { GetAiConfigDiffRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: ApiKeyHeader
    apiKey: "YOUR API KEY",
    // Configure HTTP bearer authorization: bearer_auth
    accessToken: "YOUR BEARER TOKEN",
  });
  const api = new CrateApiAiConfigApi(config);

  const body = {
    // number
    id: 56,
  } satisfies GetAiConfigDiffRequest;

  try {
    const data = await api.getAiConfigDiff(body);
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
| **id** | `number` |  | [Defaults to `undefined`] |

### Return type

[**AiConfigDiffRead**](AiConfigDiffRead.md)

### Authorization

[ApiKeyHeader](../README.md#ApiKeyHeader), [bearer_auth](../README.md#bearer_auth)

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Get AI config diff proposal |  -  |
| **401** | Unauthorized |  -  |
| **404** | Resource not found |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## proposeAiClusters

> AiClusterProposalRead proposeAiClusters()



### Example

```ts
import {
  Configuration,
  CrateApiAiConfigApi,
} from '@pulsegrid/sdk';
import type { ProposeAiClustersRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: ApiKeyHeader
    apiKey: "YOUR API KEY",
    // Configure HTTP bearer authorization: bearer_auth
    accessToken: "YOUR BEARER TOKEN",
  });
  const api = new CrateApiAiConfigApi(config);

  try {
    const data = await api.proposeAiClusters();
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

[**AiClusterProposalRead**](AiClusterProposalRead.md)

### Authorization

[ApiKeyHeader](../README.md#ApiKeyHeader), [bearer_auth](../README.md#bearer_auth)

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **201** | Propose monitor clusters |  -  |
| **401** | Unauthorized |  -  |
| **403** | Requires writer role |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## sloExplanation

> AiExplanationRead sloExplanation(sloId)



### Example

```ts
import {
  Configuration,
  CrateApiAiConfigApi,
} from '@pulsegrid/sdk';
import type { SloExplanationRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: ApiKeyHeader
    apiKey: "YOUR API KEY",
    // Configure HTTP bearer authorization: bearer_auth
    accessToken: "YOUR BEARER TOKEN",
  });
  const api = new CrateApiAiConfigApi(config);

  const body = {
    // number
    sloId: 56,
  } satisfies SloExplanationRequest;

  try {
    const data = await api.sloExplanation(body);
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

[**AiExplanationRead**](AiExplanationRead.md)

### Authorization

[ApiKeyHeader](../README.md#ApiKeyHeader), [bearer_auth](../README.md#bearer_auth)

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | AI explanation of an SLO breach risk |  -  |
| **401** | Unauthorized |  -  |
| **404** | Resource not found |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)

