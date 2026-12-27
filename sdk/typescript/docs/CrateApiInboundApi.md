# CrateApiInboundApi

All URIs are relative to *http://localhost*

| Method | HTTP request | Description |
|------------- | ------------- | -------------|
| [**createInboundIntegration**](CrateApiInboundApi.md#createinboundintegration) | **POST** /api/v1/inbound-integrations |  |
| [**deleteInboundIntegration**](CrateApiInboundApi.md#deleteinboundintegration) | **DELETE** /api/v1/inbound-integrations/{integration_id} |  |
| [**getInboundIntegration**](CrateApiInboundApi.md#getinboundintegration) | **GET** /api/v1/inbound-integrations/{integration_id} |  |
| [**ingestAlert**](CrateApiInboundApi.md#ingestalert) | **POST** /api/v1/ingest/{ingest_token} |  |
| [**listInboundIntegrationEvents**](CrateApiInboundApi.md#listinboundintegrationevents) | **GET** /api/v1/inbound-integrations/{integration_id}/events |  |
| [**listInboundIntegrations**](CrateApiInboundApi.md#listinboundintegrations) | **GET** /api/v1/inbound-integrations |  |
| [**patchInboundIntegration**](CrateApiInboundApi.md#patchinboundintegration) | **PATCH** /api/v1/inbound-integrations/{integration_id} |  |



## createInboundIntegration

> InboundIntegrationRead createInboundIntegration(body)



### Example

```ts
import {
  Configuration,
  CrateApiInboundApi,
} from '@pulsegrid/sdk';
import type { CreateInboundIntegrationRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const api = new CrateApiInboundApi();

  const body = {
    // any | InboundIntegrationCreateRequest
    body: ...,
  } satisfies CreateInboundIntegrationRequest;

  try {
    const data = await api.createInboundIntegration(body);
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
| **body** | `any` | InboundIntegrationCreateRequest | |

### Return type

[**InboundIntegrationRead**](InboundIntegrationRead.md)

### Authorization

No authorization required

### HTTP request headers

- **Content-Type**: `application/json`
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **201** | Created inbound integration |  -  |
| **401** | Unauthorized |  -  |
| **403** | Requires role: owner, admin |  -  |
| **422** | Validation error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## deleteInboundIntegration

> deleteInboundIntegration(integrationId)



### Example

```ts
import {
  Configuration,
  CrateApiInboundApi,
} from '@pulsegrid/sdk';
import type { DeleteInboundIntegrationRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const api = new CrateApiInboundApi();

  const body = {
    // number | Integration id
    integrationId: 56,
  } satisfies DeleteInboundIntegrationRequest;

  try {
    const data = await api.deleteInboundIntegration(body);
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
| **integrationId** | `number` | Integration id | [Defaults to `undefined`] |

### Return type

`void` (Empty response body)

### Authorization

No authorization required

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: Not defined


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **204** | Inbound integration deleted |  -  |
| **401** | Unauthorized |  -  |
| **403** | Requires role: owner, admin |  -  |
| **404** | Inbound integration not found |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## getInboundIntegration

> InboundIntegrationRead getInboundIntegration(integrationId)



### Example

```ts
import {
  Configuration,
  CrateApiInboundApi,
} from '@pulsegrid/sdk';
import type { GetInboundIntegrationRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const api = new CrateApiInboundApi();

  const body = {
    // number | Integration id
    integrationId: 56,
  } satisfies GetInboundIntegrationRequest;

  try {
    const data = await api.getInboundIntegration(body);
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
| **integrationId** | `number` | Integration id | [Defaults to `undefined`] |

### Return type

[**InboundIntegrationRead**](InboundIntegrationRead.md)

### Authorization

No authorization required

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Inbound integration |  -  |
| **401** | Unauthorized |  -  |
| **404** | Inbound integration not found |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## ingestAlert

> IngestResponse ingestAlert(ingestToken)



### Example

```ts
import {
  Configuration,
  CrateApiInboundApi,
} from '@pulsegrid/sdk';
import type { IngestAlertRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const api = new CrateApiInboundApi();

  const body = {
    // string | Ingest token
    ingestToken: ingestToken_example,
  } satisfies IngestAlertRequest;

  try {
    const data = await api.ingestAlert(body);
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
| **ingestToken** | `string` | Ingest token | [Defaults to `undefined`] |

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
| **200** | Alert received |  -  |
| **403** | Inbound integration is inactive |  -  |
| **404** | Inbound integration not found |  -  |
| **413** | Request body too large |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## listInboundIntegrationEvents

> Array&lt;InboundEventRead&gt; listInboundIntegrationEvents(integrationId)



### Example

```ts
import {
  Configuration,
  CrateApiInboundApi,
} from '@pulsegrid/sdk';
import type { ListInboundIntegrationEventsRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const api = new CrateApiInboundApi();

  const body = {
    // number | Integration id
    integrationId: 56,
  } satisfies ListInboundIntegrationEventsRequest;

  try {
    const data = await api.listInboundIntegrationEvents(body);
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
| **integrationId** | `number` | Integration id | [Defaults to `undefined`] |

### Return type

[**Array&lt;InboundEventRead&gt;**](InboundEventRead.md)

### Authorization

No authorization required

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Recent events for the integration |  -  |
| **401** | Unauthorized |  -  |
| **404** | Inbound integration not found |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## listInboundIntegrations

> Array&lt;InboundIntegrationRead&gt; listInboundIntegrations()



### Example

```ts
import {
  Configuration,
  CrateApiInboundApi,
} from '@pulsegrid/sdk';
import type { ListInboundIntegrationsRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: ApiKeyHeader
    apiKey: "YOUR API KEY",
    // Configure HTTP bearer authorization: bearer_auth
    accessToken: "YOUR BEARER TOKEN",
  });
  const api = new CrateApiInboundApi(config);

  try {
    const data = await api.listInboundIntegrations();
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

[ApiKeyHeader](../README.md#ApiKeyHeader), [bearer_auth](../README.md#bearer_auth)

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Inbound integrations for the current org |  -  |
| **401** | Unauthorized |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## patchInboundIntegration

> InboundIntegrationRead patchInboundIntegration(integrationId, body)



### Example

```ts
import {
  Configuration,
  CrateApiInboundApi,
} from '@pulsegrid/sdk';
import type { PatchInboundIntegrationRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const api = new CrateApiInboundApi();

  const body = {
    // number | Integration id
    integrationId: 56,
    // any | InboundIntegrationPatchRequest
    body: ...,
  } satisfies PatchInboundIntegrationRequest;

  try {
    const data = await api.patchInboundIntegration(body);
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
| **integrationId** | `number` | Integration id | [Defaults to `undefined`] |
| **body** | `any` | InboundIntegrationPatchRequest | |

### Return type

[**InboundIntegrationRead**](InboundIntegrationRead.md)

### Authorization

No authorization required

### HTTP request headers

- **Content-Type**: `application/json`
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Updated inbound integration |  -  |
| **401** | Unauthorized |  -  |
| **403** | Requires role: owner, admin |  -  |
| **404** | Inbound integration not found |  -  |
| **422** | Validation error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)

