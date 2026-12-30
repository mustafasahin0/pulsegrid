# CrateApiCertificatesApi

All URIs are relative to *http://localhost*

| Method | HTTP request | Description |
|------------- | ------------- | -------------|
| [**createCertificate**](CrateApiCertificatesApi.md#createcertificate) | **POST** /api/v1/certificates |  |
| [**deleteCertificate**](CrateApiCertificatesApi.md#deletecertificate) | **DELETE** /api/v1/certificates/{certificate_id} |  |
| [**getCertificate**](CrateApiCertificatesApi.md#getcertificate) | **GET** /api/v1/certificates/{certificate_id} |  |
| [**listCertificateDigest**](CrateApiCertificatesApi.md#listcertificatedigest) | **GET** /api/v1/certificates/digest |  |
| [**listCertificates**](CrateApiCertificatesApi.md#listcertificates) | **GET** /api/v1/certificates |  |
| [**listExpiringCertificates**](CrateApiCertificatesApi.md#listexpiringcertificates) | **GET** /api/v1/certificates/expiring |  |
| [**recordCertificateCheck**](CrateApiCertificatesApi.md#recordcertificatecheck) | **POST** /api/v1/certificates/{certificate_id}/record-check |  |
| [**updateCertificate**](CrateApiCertificatesApi.md#updatecertificate) | **PATCH** /api/v1/certificates/{certificate_id} |  |



## createCertificate

> CertificateRead createCertificate(body)



### Example

```ts
import {
  Configuration,
  CrateApiCertificatesApi,
} from '@pulsegrid/sdk';
import type { CreateCertificateRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: ApiKeyHeader
    apiKey: "YOUR API KEY",
    // Configure HTTP bearer authorization: bearer_auth
    accessToken: "YOUR BEARER TOKEN",
  });
  const api = new CrateApiCertificatesApi(config);

  const body = {
    // any | Create certificate request
    body: ...,
  } satisfies CreateCertificateRequest;

  try {
    const data = await api.createCertificate(body);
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
| **body** | `any` | Create certificate request | |

### Return type

[**CertificateRead**](CertificateRead.md)

### Authorization

[ApiKeyHeader](../README.md#ApiKeyHeader), [bearer_auth](../README.md#bearer_auth)

### HTTP request headers

- **Content-Type**: `application/json`
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **201** | Create certificate |  -  |
| **401** | Unauthorized |  -  |
| **403** | Forbidden |  -  |
| **410** | Manual certificate creation is deprecated; use the AI copilot |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## deleteCertificate

> deleteCertificate(certificateId)



### Example

```ts
import {
  Configuration,
  CrateApiCertificatesApi,
} from '@pulsegrid/sdk';
import type { DeleteCertificateRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: ApiKeyHeader
    apiKey: "YOUR API KEY",
    // Configure HTTP bearer authorization: bearer_auth
    accessToken: "YOUR BEARER TOKEN",
  });
  const api = new CrateApiCertificatesApi(config);

  const body = {
    // number
    certificateId: 56,
  } satisfies DeleteCertificateRequest;

  try {
    const data = await api.deleteCertificate(body);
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

[ApiKeyHeader](../README.md#ApiKeyHeader), [bearer_auth](../README.md#bearer_auth)

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: Not defined


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **204** | Delete certificate |  -  |
| **401** | Unauthorized |  -  |
| **403** | Forbidden |  -  |
| **404** | Resource not found |  -  |
| **410** | Manual certificate deletion is deprecated; use the AI copilot |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## getCertificate

> CertificateRead getCertificate(certificateId)



### Example

```ts
import {
  Configuration,
  CrateApiCertificatesApi,
} from '@pulsegrid/sdk';
import type { GetCertificateRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: ApiKeyHeader
    apiKey: "YOUR API KEY",
    // Configure HTTP bearer authorization: bearer_auth
    accessToken: "YOUR BEARER TOKEN",
  });
  const api = new CrateApiCertificatesApi(config);

  const body = {
    // number
    certificateId: 56,
  } satisfies GetCertificateRequest;

  try {
    const data = await api.getCertificate(body);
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

[ApiKeyHeader](../README.md#ApiKeyHeader), [bearer_auth](../README.md#bearer_auth)

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Get certificate |  -  |
| **401** | Unauthorized |  -  |
| **404** | Resource not found |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## listCertificateDigest

> CertificateDigestRead listCertificateDigest()



### Example

```ts
import {
  Configuration,
  CrateApiCertificatesApi,
} from '@pulsegrid/sdk';
import type { ListCertificateDigestRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: ApiKeyHeader
    apiKey: "YOUR API KEY",
    // Configure HTTP bearer authorization: bearer_auth
    accessToken: "YOUR BEARER TOKEN",
  });
  const api = new CrateApiCertificatesApi(config);

  try {
    const data = await api.listCertificateDigest();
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

[**CertificateDigestRead**](CertificateDigestRead.md)

### Authorization

[ApiKeyHeader](../README.md#ApiKeyHeader), [bearer_auth](../README.md#bearer_auth)

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Certificate digest |  -  |
| **401** | Unauthorized |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## listCertificates

> Array&lt;CertificateRead&gt; listCertificates()



### Example

```ts
import {
  Configuration,
  CrateApiCertificatesApi,
} from '@pulsegrid/sdk';
import type { ListCertificatesRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: ApiKeyHeader
    apiKey: "YOUR API KEY",
    // Configure HTTP bearer authorization: bearer_auth
    accessToken: "YOUR BEARER TOKEN",
  });
  const api = new CrateApiCertificatesApi(config);

  try {
    const data = await api.listCertificates();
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

[ApiKeyHeader](../README.md#ApiKeyHeader), [bearer_auth](../README.md#bearer_auth)

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | List certificates |  -  |
| **401** | Unauthorized |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## listExpiringCertificates

> Array&lt;CertificateRead&gt; listExpiringCertificates()



### Example

```ts
import {
  Configuration,
  CrateApiCertificatesApi,
} from '@pulsegrid/sdk';
import type { ListExpiringCertificatesRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: ApiKeyHeader
    apiKey: "YOUR API KEY",
    // Configure HTTP bearer authorization: bearer_auth
    accessToken: "YOUR BEARER TOKEN",
  });
  const api = new CrateApiCertificatesApi(config);

  try {
    const data = await api.listExpiringCertificates();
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

[ApiKeyHeader](../README.md#ApiKeyHeader), [bearer_auth](../README.md#bearer_auth)

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | List expiring certificates |  -  |
| **401** | Unauthorized |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## recordCertificateCheck

> CertificateRead recordCertificateCheck(certificateId, body)



### Example

```ts
import {
  Configuration,
  CrateApiCertificatesApi,
} from '@pulsegrid/sdk';
import type { RecordCertificateCheckRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: ApiKeyHeader
    apiKey: "YOUR API KEY",
    // Configure HTTP bearer authorization: bearer_auth
    accessToken: "YOUR BEARER TOKEN",
  });
  const api = new CrateApiCertificatesApi(config);

  const body = {
    // number
    certificateId: 56,
    // any | Record certificate check request
    body: ...,
  } satisfies RecordCertificateCheckRequest;

  try {
    const data = await api.recordCertificateCheck(body);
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
| **body** | `any` | Record certificate check request | |

### Return type

[**CertificateRead**](CertificateRead.md)

### Authorization

[ApiKeyHeader](../README.md#ApiKeyHeader), [bearer_auth](../README.md#bearer_auth)

### HTTP request headers

- **Content-Type**: `application/json`
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **201** | Record certificate check |  -  |
| **401** | Unauthorized |  -  |
| **403** | Forbidden |  -  |
| **404** | Resource not found |  -  |
| **410** | Manual certificate checks are deprecated; the worker sweep performs checks |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## updateCertificate

> CertificateRead updateCertificate(certificateId, body)



### Example

```ts
import {
  Configuration,
  CrateApiCertificatesApi,
} from '@pulsegrid/sdk';
import type { UpdateCertificateRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: ApiKeyHeader
    apiKey: "YOUR API KEY",
    // Configure HTTP bearer authorization: bearer_auth
    accessToken: "YOUR BEARER TOKEN",
  });
  const api = new CrateApiCertificatesApi(config);

  const body = {
    // number
    certificateId: 56,
    // any | Update certificate request
    body: ...,
  } satisfies UpdateCertificateRequest;

  try {
    const data = await api.updateCertificate(body);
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
| **body** | `any` | Update certificate request | |

### Return type

[**CertificateRead**](CertificateRead.md)

### Authorization

[ApiKeyHeader](../README.md#ApiKeyHeader), [bearer_auth](../README.md#bearer_auth)

### HTTP request headers

- **Content-Type**: `application/json`
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Update certificate |  -  |
| **401** | Unauthorized |  -  |
| **403** | Forbidden |  -  |
| **404** | Resource not found |  -  |
| **410** | Manual certificate updates are deprecated; use the AI copilot |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)

