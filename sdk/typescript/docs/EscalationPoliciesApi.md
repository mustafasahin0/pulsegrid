# EscalationPoliciesApi

All URIs are relative to *http://localhost*

| Method | HTTP request | Description |
|------------- | ------------- | -------------|
| [**createEscalationPolicyApiV1EscalationPoliciesPost**](EscalationPoliciesApi.md#createescalationpolicyapiv1escalationpoliciespost) | **POST** /api/v1/escalation-policies | Create Escalation Policy |
| [**deleteEscalationPolicyApiV1EscalationPoliciesPolicyIdDelete**](EscalationPoliciesApi.md#deleteescalationpolicyapiv1escalationpoliciespolicyiddelete) | **DELETE** /api/v1/escalation-policies/{policy_id} | Delete Escalation Policy |
| [**getEscalationPolicyApiV1EscalationPoliciesPolicyIdGet**](EscalationPoliciesApi.md#getescalationpolicyapiv1escalationpoliciespolicyidget) | **GET** /api/v1/escalation-policies/{policy_id} | Get Escalation Policy |
| [**listEscalationPoliciesApiV1EscalationPoliciesGet**](EscalationPoliciesApi.md#listescalationpoliciesapiv1escalationpoliciesget) | **GET** /api/v1/escalation-policies | List Escalation Policies |
| [**updateEscalationPolicyApiV1EscalationPoliciesPolicyIdPatch**](EscalationPoliciesApi.md#updateescalationpolicyapiv1escalationpoliciespolicyidpatch) | **PATCH** /api/v1/escalation-policies/{policy_id} | Update Escalation Policy |



## createEscalationPolicyApiV1EscalationPoliciesPost

> EscalationPolicyRead createEscalationPolicyApiV1EscalationPoliciesPost(escalationPolicyCreateRequest)

Create Escalation Policy

### Example

```ts
import {
  Configuration,
  EscalationPoliciesApi,
} from '@pulsegrid/sdk';
import type { CreateEscalationPolicyApiV1EscalationPoliciesPostRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new EscalationPoliciesApi(config);

  const body = {
    // EscalationPolicyCreateRequest
    escalationPolicyCreateRequest: ...,
  } satisfies CreateEscalationPolicyApiV1EscalationPoliciesPostRequest;

  try {
    const data = await api.createEscalationPolicyApiV1EscalationPoliciesPost(body);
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
| **escalationPolicyCreateRequest** | [EscalationPolicyCreateRequest](EscalationPolicyCreateRequest.md) |  | |

### Return type

[**EscalationPolicyRead**](EscalationPolicyRead.md)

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


## deleteEscalationPolicyApiV1EscalationPoliciesPolicyIdDelete

> deleteEscalationPolicyApiV1EscalationPoliciesPolicyIdDelete(policyId)

Delete Escalation Policy

### Example

```ts
import {
  Configuration,
  EscalationPoliciesApi,
} from '@pulsegrid/sdk';
import type { DeleteEscalationPolicyApiV1EscalationPoliciesPolicyIdDeleteRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new EscalationPoliciesApi(config);

  const body = {
    // number
    policyId: 56,
  } satisfies DeleteEscalationPolicyApiV1EscalationPoliciesPolicyIdDeleteRequest;

  try {
    const data = await api.deleteEscalationPolicyApiV1EscalationPoliciesPolicyIdDelete(body);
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


## getEscalationPolicyApiV1EscalationPoliciesPolicyIdGet

> EscalationPolicyRead getEscalationPolicyApiV1EscalationPoliciesPolicyIdGet(policyId)

Get Escalation Policy

### Example

```ts
import {
  Configuration,
  EscalationPoliciesApi,
} from '@pulsegrid/sdk';
import type { GetEscalationPolicyApiV1EscalationPoliciesPolicyIdGetRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new EscalationPoliciesApi(config);

  const body = {
    // number
    policyId: 56,
  } satisfies GetEscalationPolicyApiV1EscalationPoliciesPolicyIdGetRequest;

  try {
    const data = await api.getEscalationPolicyApiV1EscalationPoliciesPolicyIdGet(body);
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

[**EscalationPolicyRead**](EscalationPolicyRead.md)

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


## listEscalationPoliciesApiV1EscalationPoliciesGet

> Array&lt;EscalationPolicyRead&gt; listEscalationPoliciesApiV1EscalationPoliciesGet()

List Escalation Policies

### Example

```ts
import {
  Configuration,
  EscalationPoliciesApi,
} from '@pulsegrid/sdk';
import type { ListEscalationPoliciesApiV1EscalationPoliciesGetRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new EscalationPoliciesApi(config);

  try {
    const data = await api.listEscalationPoliciesApiV1EscalationPoliciesGet();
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

[**Array&lt;EscalationPolicyRead&gt;**](EscalationPolicyRead.md)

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


## updateEscalationPolicyApiV1EscalationPoliciesPolicyIdPatch

> EscalationPolicyRead updateEscalationPolicyApiV1EscalationPoliciesPolicyIdPatch(policyId, escalationPolicyUpdateRequest)

Update Escalation Policy

### Example

```ts
import {
  Configuration,
  EscalationPoliciesApi,
} from '@pulsegrid/sdk';
import type { UpdateEscalationPolicyApiV1EscalationPoliciesPolicyIdPatchRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new EscalationPoliciesApi(config);

  const body = {
    // number
    policyId: 56,
    // EscalationPolicyUpdateRequest
    escalationPolicyUpdateRequest: ...,
  } satisfies UpdateEscalationPolicyApiV1EscalationPoliciesPolicyIdPatchRequest;

  try {
    const data = await api.updateEscalationPolicyApiV1EscalationPoliciesPolicyIdPatch(body);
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
| **escalationPolicyUpdateRequest** | [EscalationPolicyUpdateRequest](EscalationPolicyUpdateRequest.md) |  | |

### Return type

[**EscalationPolicyRead**](EscalationPolicyRead.md)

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

