# CrateApiMfaApi

All URIs are relative to *http://localhost*

| Method | HTTP request | Description |
|------------- | ------------- | -------------|
| [**mfaConfirm**](CrateApiMfaApi.md#mfaconfirm) | **POST** /api/v1/auth/mfa/confirm |  |
| [**mfaDisable**](CrateApiMfaApi.md#mfadisable) | **POST** /api/v1/auth/mfa/disable |  |
| [**mfaEnroll**](CrateApiMfaApi.md#mfaenroll) | **POST** /api/v1/auth/mfa/enroll |  |
| [**mfaRegenerateBackupCodes**](CrateApiMfaApi.md#mfaregeneratebackupcodes) | **POST** /api/v1/auth/mfa/backup-codes/regenerate |  |
| [**mfaStatus**](CrateApiMfaApi.md#mfastatus) | **GET** /api/v1/auth/mfa/status |  |
| [**mfaVerify**](CrateApiMfaApi.md#mfaverify) | **POST** /api/v1/auth/mfa/verify |  |



## mfaConfirm

> MfaConfirmResponse mfaConfirm(body)



### Example

```ts
import {
  Configuration,
  CrateApiMfaApi,
} from '@pulsegrid/sdk';
import type { MfaConfirmRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const api = new CrateApiMfaApi();

  const body = {
    // any | MfaConfirmRequest
    body: ...,
  } satisfies MfaConfirmRequest;

  try {
    const data = await api.mfaConfirm(body);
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
| **body** | `any` | MfaConfirmRequest | |

### Return type

[**MfaConfirmResponse**](MfaConfirmResponse.md)

### Authorization

No authorization required

### HTTP request headers

- **Content-Type**: `application/json`
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | MFA enabled |  -  |
| **401** | Invalid code |  -  |
| **409** | No pending enrollment or MFA already enabled |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## mfaDisable

> any mfaDisable(body)



### Example

```ts
import {
  Configuration,
  CrateApiMfaApi,
} from '@pulsegrid/sdk';
import type { MfaDisableRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const api = new CrateApiMfaApi();

  const body = {
    // any | MfaStepUpRequest
    body: ...,
  } satisfies MfaDisableRequest;

  try {
    const data = await api.mfaDisable(body);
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
| **body** | `any` | MfaStepUpRequest | |

### Return type

**any**

### Authorization

No authorization required

### HTTP request headers

- **Content-Type**: `application/json`
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | MFA disabled |  -  |
| **401** | Invalid code |  -  |
| **409** | MFA is not enabled |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## mfaEnroll

> MfaEnrollResponse mfaEnroll()



### Example

```ts
import {
  Configuration,
  CrateApiMfaApi,
} from '@pulsegrid/sdk';
import type { MfaEnrollRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const api = new CrateApiMfaApi();

  try {
    const data = await api.mfaEnroll();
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

[**MfaEnrollResponse**](MfaEnrollResponse.md)

### Authorization

No authorization required

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | New pending enrollment |  -  |
| **401** | Unauthorized |  -  |
| **403** | API keys cannot access this endpoint |  -  |
| **409** | MFA is already enabled |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## mfaRegenerateBackupCodes

> MfaBackupCodesResponse mfaRegenerateBackupCodes(body)



### Example

```ts
import {
  Configuration,
  CrateApiMfaApi,
} from '@pulsegrid/sdk';
import type { MfaRegenerateBackupCodesRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const api = new CrateApiMfaApi();

  const body = {
    // any | MfaStepUpRequest
    body: ...,
  } satisfies MfaRegenerateBackupCodesRequest;

  try {
    const data = await api.mfaRegenerateBackupCodes(body);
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
| **body** | `any` | MfaStepUpRequest | |

### Return type

[**MfaBackupCodesResponse**](MfaBackupCodesResponse.md)

### Authorization

No authorization required

### HTTP request headers

- **Content-Type**: `application/json`
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Fresh backup codes |  -  |
| **401** | Invalid code |  -  |
| **409** | MFA is not enabled |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## mfaStatus

> MfaStatusResponse mfaStatus()



### Example

```ts
import {
  Configuration,
  CrateApiMfaApi,
} from '@pulsegrid/sdk';
import type { MfaStatusRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const api = new CrateApiMfaApi();

  try {
    const data = await api.mfaStatus();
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

[**MfaStatusResponse**](MfaStatusResponse.md)

### Authorization

No authorization required

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | MFA status |  -  |
| **401** | Unauthorized |  -  |
| **403** | API keys cannot access this endpoint |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## mfaVerify

> TokenPair mfaVerify(body)



### Example

```ts
import {
  Configuration,
  CrateApiMfaApi,
} from '@pulsegrid/sdk';
import type { MfaVerifyRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const api = new CrateApiMfaApi();

  const body = {
    // any | MfaVerifyRequest
    body: ...,
  } satisfies MfaVerifyRequest;

  try {
    const data = await api.mfaVerify(body);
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
| **body** | `any` | MfaVerifyRequest | |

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
| **401** | Invalid code |  -  |
| **503** | MFA is temporarily unavailable |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)

