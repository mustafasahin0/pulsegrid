# CrateApiAuthApi

All URIs are relative to *http://localhost*

| Method | HTTP request | Description |
|------------- | ------------- | -------------|
| [**acceptInvite**](CrateApiAuthApi.md#acceptinvite) | **POST** /api/v1/auth/accept-invite |  |
| [**login**](CrateApiAuthApi.md#login) | **POST** /api/v1/auth/login |  |
| [**refresh**](CrateApiAuthApi.md#refresh) | **POST** /api/v1/auth/refresh |  |
| [**register**](CrateApiAuthApi.md#register) | **POST** /api/v1/auth/register |  |



## acceptInvite

> TokenPair acceptInvite(body)



### Example

```ts
import {
  Configuration,
  CrateApiAuthApi,
} from '@pulsegrid/sdk';
import type { AcceptInviteRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const api = new CrateApiAuthApi();

  const body = {
    // any | AcceptInviteRequest
    body: ...,
  } satisfies AcceptInviteRequest;

  try {
    const data = await api.acceptInvite(body);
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
| **body** | `any` | AcceptInviteRequest | |

### Return type

[**TokenPair**](TokenPair.md)

### Authorization

No authorization required

### HTTP request headers

- **Content-Type**: `application/json`
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Token pair |  -  |
| **403** | Invite sent to a different email address |  -  |
| **404** | Invite not found |  -  |
| **409** | Email already registered |  -  |
| **410** | Invite already accepted, superseded, or expired |  -  |
| **422** | Validation error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## login

> LoginResponse login(body)



### Example

```ts
import {
  Configuration,
  CrateApiAuthApi,
} from '@pulsegrid/sdk';
import type { LoginRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const api = new CrateApiAuthApi();

  const body = {
    // any | LoginRequest
    body: ...,
  } satisfies LoginRequest;

  try {
    const data = await api.login(body);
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
| **body** | `any` | LoginRequest | |

### Return type

[**LoginResponse**](LoginResponse.md)

### Authorization

No authorization required

### HTTP request headers

- **Content-Type**: `application/json`
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Token pair or MFA challenge |  -  |
| **401** | Invalid email or password |  -  |
| **422** | Validation error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## refresh

> TokenPair refresh(body)



### Example

```ts
import {
  Configuration,
  CrateApiAuthApi,
} from '@pulsegrid/sdk';
import type { RefreshRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const api = new CrateApiAuthApi();

  const body = {
    // any | RefreshRequest
    body: ...,
  } satisfies RefreshRequest;

  try {
    const data = await api.refresh(body);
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
| **body** | `any` | RefreshRequest | |

### Return type

[**TokenPair**](TokenPair.md)

### Authorization

No authorization required

### HTTP request headers

- **Content-Type**: `application/json`
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | New token pair |  -  |
| **401** | Invalid, revoked, or replayed refresh token |  -  |
| **422** | Validation error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## register

> TokenPair register(body)



### Example

```ts
import {
  Configuration,
  CrateApiAuthApi,
} from '@pulsegrid/sdk';
import type { RegisterRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const api = new CrateApiAuthApi();

  const body = {
    // any | RegisterRequest
    body: ...,
  } satisfies RegisterRequest;

  try {
    const data = await api.register(body);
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
| **body** | `any` | RegisterRequest | |

### Return type

[**TokenPair**](TokenPair.md)

### Authorization

No authorization required

### HTTP request headers

- **Content-Type**: `application/json`
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **201** | Token pair |  -  |
| **409** | Email already registered or slug allocation exhausted |  -  |
| **422** | Validation error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)

