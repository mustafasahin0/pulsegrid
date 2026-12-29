# CrateApiEscalationPoliciesApi

All URIs are relative to *http://localhost*

| Method | HTTP request | Description |
|------------- | ------------- | -------------|
| [**createEscalationPolicy**](CrateApiEscalationPoliciesApi.md#createescalationpolicy) | **POST** /api/v1/escalation-policies |  |
| [**deleteEscalationPolicy**](CrateApiEscalationPoliciesApi.md#deleteescalationpolicy) | **DELETE** /api/v1/escalation-policies/{policy_id} |  |
| [**getEscalationPolicy**](CrateApiEscalationPoliciesApi.md#getescalationpolicy) | **GET** /api/v1/escalation-policies/{policy_id} |  |
| [**listEscalationPolicies**](CrateApiEscalationPoliciesApi.md#listescalationpolicies) | **GET** /api/v1/escalation-policies |  |
| [**updateEscalationPolicy**](CrateApiEscalationPoliciesApi.md#updateescalationpolicy) | **PATCH** /api/v1/escalation-policies/{policy_id} |  |



## createEscalationPolicy

> createEscalationPolicy(body)



### Example

```ts
import {
  Configuration,
  CrateApiEscalationPoliciesApi,
} from '@pulsegrid/sdk';
import type { CreateEscalationPolicyRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: ApiKeyHeader
    apiKey: "YOUR API KEY",
    // Configure HTTP bearer authorization: bearer_auth
    accessToken: "YOUR BEARER TOKEN",
  });
  const api = new CrateApiEscalationPoliciesApi(config);

  const body = {
    // any | Create escalation policy request
    body: ...,
  } satisfies CreateEscalationPolicyRequest;

  try {
    const data = await api.createEscalationPolicy(body);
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
| **body** | `any` | Create escalation policy request | |

### Return type

`void` (Empty response body)

### Authorization

[ApiKeyHeader](../README.md#ApiKeyHeader), [bearer_auth](../README.md#bearer_auth)

### HTTP request headers

- **Content-Type**: `application/json`
- **Accept**: Not defined


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **401** | Unauthorized |  -  |
| **403** | Requires a writer role |  -  |
| **410** | Manual escalation policy creation is deprecated; use the AI copilot |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## deleteEscalationPolicy

> deleteEscalationPolicy(policyId)



### Example

```ts
import {
  Configuration,
  CrateApiEscalationPoliciesApi,
} from '@pulsegrid/sdk';
import type { DeleteEscalationPolicyRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: ApiKeyHeader
    apiKey: "YOUR API KEY",
    // Configure HTTP bearer authorization: bearer_auth
    accessToken: "YOUR BEARER TOKEN",
  });
  const api = new CrateApiEscalationPoliciesApi(config);

  const body = {
    // number
    policyId: 56,
  } satisfies DeleteEscalationPolicyRequest;

  try {
    const data = await api.deleteEscalationPolicy(body);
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
| **policyId** | `number` |  | [Defaults to `undefined`] |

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
| **401** | Unauthorized |  -  |
| **403** | Requires a writer role |  -  |
| **404** | Resource not found |  -  |
| **410** | Manual escalation policy deletion is deprecated; use the AI copilot |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## getEscalationPolicy

> getEscalationPolicy(policyId)



### Example

```ts
import {
  Configuration,
  CrateApiEscalationPoliciesApi,
} from '@pulsegrid/sdk';
import type { GetEscalationPolicyRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: ApiKeyHeader
    apiKey: "YOUR API KEY",
    // Configure HTTP bearer authorization: bearer_auth
    accessToken: "YOUR BEARER TOKEN",
  });
  const api = new CrateApiEscalationPoliciesApi(config);

  const body = {
    // number
    policyId: 56,
  } satisfies GetEscalationPolicyRequest;

  try {
    const data = await api.getEscalationPolicy(body);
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
| **policyId** | `number` |  | [Defaults to `undefined`] |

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
| **200** | Get escalation policy |  -  |
| **401** | Unauthorized |  -  |
| **404** | Resource not found |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## listEscalationPolicies

> listEscalationPolicies()



### Example

```ts
import {
  Configuration,
  CrateApiEscalationPoliciesApi,
} from '@pulsegrid/sdk';
import type { ListEscalationPoliciesRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: ApiKeyHeader
    apiKey: "YOUR API KEY",
    // Configure HTTP bearer authorization: bearer_auth
    accessToken: "YOUR BEARER TOKEN",
  });
  const api = new CrateApiEscalationPoliciesApi(config);

  try {
    const data = await api.listEscalationPolicies();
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

`void` (Empty response body)

### Authorization

[ApiKeyHeader](../README.md#ApiKeyHeader), [bearer_auth](../README.md#bearer_auth)

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: Not defined


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | List escalation policies |  -  |
| **401** | Unauthorized |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## updateEscalationPolicy

> updateEscalationPolicy(policyId, body)



### Example

```ts
import {
  Configuration,
  CrateApiEscalationPoliciesApi,
} from '@pulsegrid/sdk';
import type { UpdateEscalationPolicyRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: ApiKeyHeader
    apiKey: "YOUR API KEY",
    // Configure HTTP bearer authorization: bearer_auth
    accessToken: "YOUR BEARER TOKEN",
  });
  const api = new CrateApiEscalationPoliciesApi(config);

  const body = {
    // number
    policyId: 56,
    // any | Update escalation policy request
    body: ...,
  } satisfies UpdateEscalationPolicyRequest;

  try {
    const data = await api.updateEscalationPolicy(body);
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
| **policyId** | `number` |  | [Defaults to `undefined`] |
| **body** | `any` | Update escalation policy request | |

### Return type

`void` (Empty response body)

### Authorization

[ApiKeyHeader](../README.md#ApiKeyHeader), [bearer_auth](../README.md#bearer_auth)

### HTTP request headers

- **Content-Type**: `application/json`
- **Accept**: Not defined


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **401** | Unauthorized |  -  |
| **403** | Requires a writer role |  -  |
| **404** | Resource not found |  -  |
| **410** | Manual escalation policy edits are deprecated; use the AI copilot |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)

