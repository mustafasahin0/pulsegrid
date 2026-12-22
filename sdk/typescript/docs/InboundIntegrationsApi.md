# InboundIntegrationsApi

All URIs are relative to *http://localhost*

| Method | HTTP request | Description |
|------------- | ------------- | -------------|
| [**createInboundIntegrationApiV1InboundIntegrationsPost**](InboundIntegrationsApi.md#createinboundintegrationapiv1inboundintegrationspost) | **POST** /api/v1/inbound-integrations | Create Inbound Integration |
| [**deleteInboundIntegrationApiV1InboundIntegrationsIntegrationIdDelete**](InboundIntegrationsApi.md#deleteinboundintegrationapiv1inboundintegrationsintegrationiddelete) | **DELETE** /api/v1/inbound-integrations/{integration_id} | Delete Inbound Integration |
| [**getInboundIntegrationApiV1InboundIntegrationsIntegrationIdGet**](InboundIntegrationsApi.md#getinboundintegrationapiv1inboundintegrationsintegrationidget) | **GET** /api/v1/inbound-integrations/{integration_id} | Get Inbound Integration |
| [**ingestAlertApiV1IngestIngestTokenPost**](InboundIntegrationsApi.md#ingestalertapiv1ingestingesttokenpost) | **POST** /api/v1/ingest/{ingest_token} | Ingest Alert |
| [**listInboundIntegrationEventsApiV1InboundIntegrationsIntegrationIdEventsGet**](InboundIntegrationsApi.md#listinboundintegrationeventsapiv1inboundintegrationsintegrationideventsget) | **GET** /api/v1/inbound-integrations/{integration_id}/events | List Inbound Integration Events |
| [**listInboundIntegrationsApiV1InboundIntegrationsGet**](InboundIntegrationsApi.md#listinboundintegrationsapiv1inboundintegrationsget) | **GET** /api/v1/inbound-integrations | List Inbound Integrations |
| [**patchInboundIntegrationApiV1InboundIntegrationsIntegrationIdPatch**](InboundIntegrationsApi.md#patchinboundintegrationapiv1inboundintegrationsintegrationidpatch) | **PATCH** /api/v1/inbound-integrations/{integration_id} | Patch Inbound Integration |



## createInboundIntegrationApiV1InboundIntegrationsPost

> InboundIntegrationRead createInboundIntegrationApiV1InboundIntegrationsPost(inboundIntegrationCreateRequest)

Create Inbound Integration

### Example

```ts
import {
  Configuration,
  InboundIntegrationsApi,
} from '@pulsegrid/sdk';
import type { CreateInboundIntegrationApiV1InboundIntegrationsPostRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new InboundIntegrationsApi(config);

  const body = {
    // InboundIntegrationCreateRequest
    inboundIntegrationCreateRequest: ...,
  } satisfies CreateInboundIntegrationApiV1InboundIntegrationsPostRequest;

  try {
    const data = await api.createInboundIntegrationApiV1InboundIntegrationsPost(body);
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
| **inboundIntegrationCreateRequest** | [InboundIntegrationCreateRequest](InboundIntegrationCreateRequest.md) |  | |

### Return type

[**InboundIntegrationRead**](InboundIntegrationRead.md)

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


## deleteInboundIntegrationApiV1InboundIntegrationsIntegrationIdDelete

> deleteInboundIntegrationApiV1InboundIntegrationsIntegrationIdDelete(integrationId)

Delete Inbound Integration

### Example

```ts
import {
  Configuration,
  InboundIntegrationsApi,
} from '@pulsegrid/sdk';
import type { DeleteInboundIntegrationApiV1InboundIntegrationsIntegrationIdDeleteRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new InboundIntegrationsApi(config);

  const body = {
    // number
    integrationId: 56,
  } satisfies DeleteInboundIntegrationApiV1InboundIntegrationsIntegrationIdDeleteRequest;

  try {
    const data = await api.deleteInboundIntegrationApiV1InboundIntegrationsIntegrationIdDelete(body);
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
| **integrationId** | `number` |  | [Defaults to `undefined`] |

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


## getInboundIntegrationApiV1InboundIntegrationsIntegrationIdGet

> InboundIntegrationRead getInboundIntegrationApiV1InboundIntegrationsIntegrationIdGet(integrationId)

Get Inbound Integration

Issue #76: member-facing read — masked like the list endpoint.

### Example

```ts
import {
  Configuration,
  InboundIntegrationsApi,
} from '@pulsegrid/sdk';
import type { GetInboundIntegrationApiV1InboundIntegrationsIntegrationIdGetRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new InboundIntegrationsApi(config);

  const body = {
    // number
    integrationId: 56,
  } satisfies GetInboundIntegrationApiV1InboundIntegrationsIntegrationIdGetRequest;

  try {
    const data = await api.getInboundIntegrationApiV1InboundIntegrationsIntegrationIdGet(body);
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
| **integrationId** | `number` |  | [Defaults to `undefined`] |

### Return type

[**InboundIntegrationRead**](InboundIntegrationRead.md)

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


## ingestAlertApiV1IngestIngestTokenPost

> IngestResponse ingestAlertApiV1IngestIngestTokenPost(ingestToken)

Ingest Alert

Store one inbound alert and optionally open an incident for it.  Unknown tokens get a 404 (existence is not leaked); a known token whose integration was deactivated gets a 403 so the sending system gets actionable feedback.  Issue #179: a repeat carrying the same &#x60;&#x60;external_id&#x60;&#x60; while the first delivery\&#39;s incident is still open is linked to that incident — its id is returned in the receipt — instead of opening a duplicate; the opening transition (and its dispatch) fires only on the first delivery.

### Example

```ts
import {
  Configuration,
  InboundIntegrationsApi,
} from '@pulsegrid/sdk';
import type { IngestAlertApiV1IngestIngestTokenPostRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const api = new InboundIntegrationsApi();

  const body = {
    // string
    ingestToken: ingestToken_example,
  } satisfies IngestAlertApiV1IngestIngestTokenPostRequest;

  try {
    const data = await api.ingestAlertApiV1IngestIngestTokenPost(body);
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
| **ingestToken** | `string` |  | [Defaults to `undefined`] |

### Return type

[**IngestResponse**](IngestResponse.md)

### Authorization

No authorization required

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Successful Response |  -  |
| **422** | Validation Error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## listInboundIntegrationEventsApiV1InboundIntegrationsIntegrationIdEventsGet

> Array&lt;InboundEventRead&gt; listInboundIntegrationEventsApiV1InboundIntegrationsIntegrationIdEventsGet(integrationId)

List Inbound Integration Events

### Example

```ts
import {
  Configuration,
  InboundIntegrationsApi,
} from '@pulsegrid/sdk';
import type { ListInboundIntegrationEventsApiV1InboundIntegrationsIntegrationIdEventsGetRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new InboundIntegrationsApi(config);

  const body = {
    // number
    integrationId: 56,
  } satisfies ListInboundIntegrationEventsApiV1InboundIntegrationsIntegrationIdEventsGetRequest;

  try {
    const data = await api.listInboundIntegrationEventsApiV1InboundIntegrationsIntegrationIdEventsGet(body);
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
| **integrationId** | `number` |  | [Defaults to `undefined`] |

### Return type

[**Array&lt;InboundEventRead&gt;**](InboundEventRead.md)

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


## listInboundIntegrationsApiV1InboundIntegrationsGet

> Array&lt;InboundIntegrationRead&gt; listInboundIntegrationsApiV1InboundIntegrationsGet()

List Inbound Integrations

Issue #76: member-facing read — the ingest-token secret is masked for everyone but a human writer role that configures the senders (a write-scoped key\&#39;s synthetic admin membership is masked too).

### Example

```ts
import {
  Configuration,
  InboundIntegrationsApi,
} from '@pulsegrid/sdk';
import type { ListInboundIntegrationsApiV1InboundIntegrationsGetRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new InboundIntegrationsApi(config);

  try {
    const data = await api.listInboundIntegrationsApiV1InboundIntegrationsGet();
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

[**Array&lt;InboundIntegrationRead&gt;**](InboundIntegrationRead.md)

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


## patchInboundIntegrationApiV1InboundIntegrationsIntegrationIdPatch

> InboundIntegrationRead patchInboundIntegrationApiV1InboundIntegrationsIntegrationIdPatch(integrationId, inboundIntegrationPatchRequest)

Patch Inbound Integration

### Example

```ts
import {
  Configuration,
  InboundIntegrationsApi,
} from '@pulsegrid/sdk';
import type { PatchInboundIntegrationApiV1InboundIntegrationsIntegrationIdPatchRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new InboundIntegrationsApi(config);

  const body = {
    // number
    integrationId: 56,
    // InboundIntegrationPatchRequest
    inboundIntegrationPatchRequest: ...,
  } satisfies PatchInboundIntegrationApiV1InboundIntegrationsIntegrationIdPatchRequest;

  try {
    const data = await api.patchInboundIntegrationApiV1InboundIntegrationsIntegrationIdPatch(body);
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
| **integrationId** | `number` |  | [Defaults to `undefined`] |
| **inboundIntegrationPatchRequest** | [InboundIntegrationPatchRequest](InboundIntegrationPatchRequest.md) |  | |

### Return type

[**InboundIntegrationRead**](InboundIntegrationRead.md)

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

