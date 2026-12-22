# SlaPoliciesApi

All URIs are relative to *http://localhost*

| Method | HTTP request | Description |
|------------- | ------------- | -------------|
| [**createSlaPolicyApiV1SlaPoliciesPost**](SlaPoliciesApi.md#createslapolicyapiv1slapoliciespost) | **POST** /api/v1/sla-policies | Create Sla Policy |
| [**deleteSlaPolicyApiV1SlaPoliciesPolicyIdDelete**](SlaPoliciesApi.md#deleteslapolicyapiv1slapoliciespolicyiddelete) | **DELETE** /api/v1/sla-policies/{policy_id} | Delete Sla Policy |
| [**getSlaPolicyApiV1SlaPoliciesPolicyIdGet**](SlaPoliciesApi.md#getslapolicyapiv1slapoliciespolicyidget) | **GET** /api/v1/sla-policies/{policy_id} | Get Sla Policy |
| [**listSlaPoliciesApiV1SlaPoliciesGet**](SlaPoliciesApi.md#listslapoliciesapiv1slapoliciesget) | **GET** /api/v1/sla-policies | List Sla Policies |
| [**patchSlaPolicyApiV1SlaPoliciesPolicyIdPatch**](SlaPoliciesApi.md#patchslapolicyapiv1slapoliciespolicyidpatch) | **PATCH** /api/v1/sla-policies/{policy_id} | Patch Sla Policy |



## createSlaPolicyApiV1SlaPoliciesPost

> SlaPolicyRead createSlaPolicyApiV1SlaPoliciesPost(slaPolicyCreateRequest)

Create Sla Policy

Create one severity\&#39;s policy (409 if the org already has one).  Concurrent duplicate creates are race-safe (#154): the probe below is check-then-act, so the INSERT runs inside a SAVEPOINT (mirroring #153\&#39;s link fix) and collides on &#x60;&#x60;uq_sla_policies_pair&#x60;&#x60; (migration 0061) — the loser rolls back only its own insert, re-reads the pair, and returns the same 409 a sequential second create gets.

### Example

```ts
import {
  Configuration,
  SlaPoliciesApi,
} from '@pulsegrid/sdk';
import type { CreateSlaPolicyApiV1SlaPoliciesPostRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new SlaPoliciesApi(config);

  const body = {
    // SlaPolicyCreateRequest
    slaPolicyCreateRequest: ...,
  } satisfies CreateSlaPolicyApiV1SlaPoliciesPostRequest;

  try {
    const data = await api.createSlaPolicyApiV1SlaPoliciesPost(body);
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
| **slaPolicyCreateRequest** | [SlaPolicyCreateRequest](SlaPolicyCreateRequest.md) |  | |

### Return type

[**SlaPolicyRead**](SlaPolicyRead.md)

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


## deleteSlaPolicyApiV1SlaPoliciesPolicyIdDelete

> deleteSlaPolicyApiV1SlaPoliciesPolicyIdDelete(policyId)

Delete Sla Policy

### Example

```ts
import {
  Configuration,
  SlaPoliciesApi,
} from '@pulsegrid/sdk';
import type { DeleteSlaPolicyApiV1SlaPoliciesPolicyIdDeleteRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new SlaPoliciesApi(config);

  const body = {
    // number
    policyId: 56,
  } satisfies DeleteSlaPolicyApiV1SlaPoliciesPolicyIdDeleteRequest;

  try {
    const data = await api.deleteSlaPolicyApiV1SlaPoliciesPolicyIdDelete(body);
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


## getSlaPolicyApiV1SlaPoliciesPolicyIdGet

> SlaPolicyRead getSlaPolicyApiV1SlaPoliciesPolicyIdGet(policyId)

Get Sla Policy

### Example

```ts
import {
  Configuration,
  SlaPoliciesApi,
} from '@pulsegrid/sdk';
import type { GetSlaPolicyApiV1SlaPoliciesPolicyIdGetRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new SlaPoliciesApi(config);

  const body = {
    // number
    policyId: 56,
  } satisfies GetSlaPolicyApiV1SlaPoliciesPolicyIdGetRequest;

  try {
    const data = await api.getSlaPolicyApiV1SlaPoliciesPolicyIdGet(body);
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

[**SlaPolicyRead**](SlaPolicyRead.md)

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


## listSlaPoliciesApiV1SlaPoliciesGet

> Array&lt;SlaPolicyRead&gt; listSlaPoliciesApiV1SlaPoliciesGet()

List Sla Policies

### Example

```ts
import {
  Configuration,
  SlaPoliciesApi,
} from '@pulsegrid/sdk';
import type { ListSlaPoliciesApiV1SlaPoliciesGetRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new SlaPoliciesApi(config);

  try {
    const data = await api.listSlaPoliciesApiV1SlaPoliciesGet();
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

[**Array&lt;SlaPolicyRead&gt;**](SlaPolicyRead.md)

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


## patchSlaPolicyApiV1SlaPoliciesPolicyIdPatch

> SlaPolicyRead patchSlaPolicyApiV1SlaPoliciesPolicyIdPatch(policyId, slaPolicyPatchRequest)

Patch Sla Policy

### Example

```ts
import {
  Configuration,
  SlaPoliciesApi,
} from '@pulsegrid/sdk';
import type { PatchSlaPolicyApiV1SlaPoliciesPolicyIdPatchRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new SlaPoliciesApi(config);

  const body = {
    // number
    policyId: 56,
    // SlaPolicyPatchRequest
    slaPolicyPatchRequest: ...,
  } satisfies PatchSlaPolicyApiV1SlaPoliciesPolicyIdPatchRequest;

  try {
    const data = await api.patchSlaPolicyApiV1SlaPoliciesPolicyIdPatch(body);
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
| **slaPolicyPatchRequest** | [SlaPolicyPatchRequest](SlaPolicyPatchRequest.md) |  | |

### Return type

[**SlaPolicyRead**](SlaPolicyRead.md)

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

