# CertificatesApi

All URIs are relative to *http://localhost*

| Method | HTTP request | Description |
|------------- | ------------- | -------------|
| [**createCertificateApiV1CertificatesPost**](CertificatesApi.md#createcertificateapiv1certificatespost) | **POST** /api/v1/certificates | Create Certificate |
| [**deleteCertificateApiV1CertificatesCertificateIdDelete**](CertificatesApi.md#deletecertificateapiv1certificatescertificateiddelete) | **DELETE** /api/v1/certificates/{certificate_id} | Delete Certificate |
| [**getCertificateApiV1CertificatesCertificateIdGet**](CertificatesApi.md#getcertificateapiv1certificatescertificateidget) | **GET** /api/v1/certificates/{certificate_id} | Get Certificate |
| [**listCertificatesApiV1CertificatesGet**](CertificatesApi.md#listcertificatesapiv1certificatesget) | **GET** /api/v1/certificates | List Certificates |
| [**listExpiringCertificatesApiV1CertificatesExpiringGet**](CertificatesApi.md#listexpiringcertificatesapiv1certificatesexpiringget) | **GET** /api/v1/certificates/expiring | List Expiring Certificates |
| [**recordCertificateCheckApiV1CertificatesCertificateIdRecordCheckPost**](CertificatesApi.md#recordcertificatecheckapiv1certificatescertificateidrecordcheckpost) | **POST** /api/v1/certificates/{certificate_id}/record-check | Record Certificate Check |
| [**updateCertificateApiV1CertificatesCertificateIdPatch**](CertificatesApi.md#updatecertificateapiv1certificatescertificateidpatch) | **PATCH** /api/v1/certificates/{certificate_id} | Update Certificate |



## createCertificateApiV1CertificatesPost

> CertificateRead createCertificateApiV1CertificatesPost(certificateCreateRequest)

Create Certificate

### Example

```ts
import {
  Configuration,
  CertificatesApi,
} from '@pulsegrid/sdk';
import type { CreateCertificateApiV1CertificatesPostRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new CertificatesApi(config);

  const body = {
    // CertificateCreateRequest
    certificateCreateRequest: ...,
  } satisfies CreateCertificateApiV1CertificatesPostRequest;

  try {
    const data = await api.createCertificateApiV1CertificatesPost(body);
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
| **certificateCreateRequest** | [CertificateCreateRequest](CertificateCreateRequest.md) |  | |

### Return type

[**CertificateRead**](CertificateRead.md)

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


## deleteCertificateApiV1CertificatesCertificateIdDelete

> deleteCertificateApiV1CertificatesCertificateIdDelete(certificateId)

Delete Certificate

### Example

```ts
import {
  Configuration,
  CertificatesApi,
} from '@pulsegrid/sdk';
import type { DeleteCertificateApiV1CertificatesCertificateIdDeleteRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new CertificatesApi(config);

  const body = {
    // number
    certificateId: 56,
  } satisfies DeleteCertificateApiV1CertificatesCertificateIdDeleteRequest;

  try {
    const data = await api.deleteCertificateApiV1CertificatesCertificateIdDelete(body);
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
| **certificateId** | `number` |  | [Defaults to `undefined`] |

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


## getCertificateApiV1CertificatesCertificateIdGet

> CertificateRead getCertificateApiV1CertificatesCertificateIdGet(certificateId)

Get Certificate

### Example

```ts
import {
  Configuration,
  CertificatesApi,
} from '@pulsegrid/sdk';
import type { GetCertificateApiV1CertificatesCertificateIdGetRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new CertificatesApi(config);

  const body = {
    // number
    certificateId: 56,
  } satisfies GetCertificateApiV1CertificatesCertificateIdGetRequest;

  try {
    const data = await api.getCertificateApiV1CertificatesCertificateIdGet(body);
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
| **certificateId** | `number` |  | [Defaults to `undefined`] |

### Return type

[**CertificateRead**](CertificateRead.md)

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


## listCertificatesApiV1CertificatesGet

> Array&lt;CertificateRead&gt; listCertificatesApiV1CertificatesGet(status)

List Certificates

The inventory — alphabetical by hostname, optionally filtered by status (&#x60;&#x60;valid&#x60;&#x60; / &#x60;&#x60;expiring_soon&#x60;&#x60; / &#x60;&#x60;expired&#x60;&#x60;).

### Example

```ts
import {
  Configuration,
  CertificatesApi,
} from '@pulsegrid/sdk';
import type { ListCertificatesApiV1CertificatesGetRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new CertificatesApi(config);

  const body = {
    // string (optional)
    status: status_example,
  } satisfies ListCertificatesApiV1CertificatesGetRequest;

  try {
    const data = await api.listCertificatesApiV1CertificatesGet(body);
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
| **status** | `string` |  | [Optional] [Defaults to `undefined`] |

### Return type

[**Array&lt;CertificateRead&gt;**](CertificateRead.md)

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


## listExpiringCertificatesApiV1CertificatesExpiringGet

> Array&lt;CertificateRead&gt; listExpiringCertificatesApiV1CertificatesExpiringGet()

List Expiring Certificates

Certificates needing attention — &#x60;&#x60;expired&#x60;&#x60; or &#x60;&#x60;expiring_soon&#x60;&#x60;.  Soonest expiry first; never-checked certificates (&#x60;&#x60;expires_at&#x60;&#x60; NULL) sort last rather than jumping the queue.

### Example

```ts
import {
  Configuration,
  CertificatesApi,
} from '@pulsegrid/sdk';
import type { ListExpiringCertificatesApiV1CertificatesExpiringGetRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new CertificatesApi(config);

  try {
    const data = await api.listExpiringCertificatesApiV1CertificatesExpiringGet();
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

[**Array&lt;CertificateRead&gt;**](CertificateRead.md)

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


## recordCertificateCheckApiV1CertificatesCertificateIdRecordCheckPost

> CertificateRead recordCertificateCheckApiV1CertificatesCertificateIdRecordCheckPost(certificateId, certificateCheckRequest)

Record Certificate Check

Store an observed snapshot and recompute &#x60;&#x60;status&#x60;&#x60;.  Every body field is optional: a bare &#x60;&#x60;{}&#x60;&#x60; stamps &#x60;&#x60;last_checked_at&#x60;&#x60; and recomputes the status from the stored &#x60;&#x60;expires_at&#x60;&#x60;. Provided fields overwrite the snapshot (an explicit &#x60;&#x60;null&#x60;&#x60; clears that column). Naive &#x60;&#x60;expires_at&#x60;&#x60; values are normalized to UTC on storage.

### Example

```ts
import {
  Configuration,
  CertificatesApi,
} from '@pulsegrid/sdk';
import type { RecordCertificateCheckApiV1CertificatesCertificateIdRecordCheckPostRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new CertificatesApi(config);

  const body = {
    // number
    certificateId: 56,
    // CertificateCheckRequest
    certificateCheckRequest: ...,
  } satisfies RecordCertificateCheckApiV1CertificatesCertificateIdRecordCheckPostRequest;

  try {
    const data = await api.recordCertificateCheckApiV1CertificatesCertificateIdRecordCheckPost(body);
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
| **certificateId** | `number` |  | [Defaults to `undefined`] |
| **certificateCheckRequest** | [CertificateCheckRequest](CertificateCheckRequest.md) |  | |

### Return type

[**CertificateRead**](CertificateRead.md)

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


## updateCertificateApiV1CertificatesCertificateIdPatch

> CertificateRead updateCertificateApiV1CertificatesCertificateIdPatch(certificateId, certificatePatchRequest)

Update Certificate

### Example

```ts
import {
  Configuration,
  CertificatesApi,
} from '@pulsegrid/sdk';
import type { UpdateCertificateApiV1CertificatesCertificateIdPatchRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new CertificatesApi(config);

  const body = {
    // number
    certificateId: 56,
    // CertificatePatchRequest
    certificatePatchRequest: ...,
  } satisfies UpdateCertificateApiV1CertificatesCertificateIdPatchRequest;

  try {
    const data = await api.updateCertificateApiV1CertificatesCertificateIdPatch(body);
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
| **certificateId** | `number` |  | [Defaults to `undefined`] |
| **certificatePatchRequest** | [CertificatePatchRequest](CertificatePatchRequest.md) |  | |

### Return type

[**CertificateRead**](CertificateRead.md)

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

