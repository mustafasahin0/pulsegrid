# WebhooksApi

All URIs are relative to *http://localhost*

| Method | HTTP request | Description |
|------------- | ------------- | -------------|
| [**createWebhookApiV1WebhooksPost**](WebhooksApi.md#createwebhookapiv1webhookspost) | **POST** /api/v1/webhooks | Create Webhook |
| [**deleteWebhookApiV1WebhooksWebhookIdDelete**](WebhooksApi.md#deletewebhookapiv1webhookswebhookiddelete) | **DELETE** /api/v1/webhooks/{webhook_id} | Delete Webhook |
| [**listDeliveriesApiV1WebhooksWebhookIdDeliveriesGet**](WebhooksApi.md#listdeliveriesapiv1webhookswebhookiddeliveriesget) | **GET** /api/v1/webhooks/{webhook_id}/deliveries | List Deliveries |
| [**listWebhooksApiV1WebhooksGet**](WebhooksApi.md#listwebhooksapiv1webhooksget) | **GET** /api/v1/webhooks | List Webhooks |
| [**retryDeliveryApiV1WebhooksWebhookIdDeliveriesDeliveryIdReplayPost**](WebhooksApi.md#retrydeliveryapiv1webhookswebhookiddeliveriesdeliveryidreplaypost) | **POST** /api/v1/webhooks/{webhook_id}/deliveries/{delivery_id}/replay | Retry Delivery |
| [**revealSecretApiV1WebhooksWebhookIdSecretGet**](WebhooksApi.md#revealsecretapiv1webhookswebhookidsecretget) | **GET** /api/v1/webhooks/{webhook_id}/secret | Reveal Secret |
| [**testWebhookApiV1WebhooksWebhookIdTestPost**](WebhooksApi.md#testwebhookapiv1webhookswebhookidtestpost) | **POST** /api/v1/webhooks/{webhook_id}/test | Test Webhook |
| [**updateWebhookApiV1WebhooksWebhookIdPatch**](WebhooksApi.md#updatewebhookapiv1webhookswebhookidpatch) | **PATCH** /api/v1/webhooks/{webhook_id} | Update Webhook |



## createWebhookApiV1WebhooksPost

> WebhookRead createWebhookApiV1WebhooksPost(webhookCreateRequest)

Create Webhook

### Example

```ts
import {
  Configuration,
  WebhooksApi,
} from '@pulsegrid/sdk';
import type { CreateWebhookApiV1WebhooksPostRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new WebhooksApi(config);

  const body = {
    // WebhookCreateRequest
    webhookCreateRequest: ...,
  } satisfies CreateWebhookApiV1WebhooksPostRequest;

  try {
    const data = await api.createWebhookApiV1WebhooksPost(body);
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
| **webhookCreateRequest** | [WebhookCreateRequest](WebhookCreateRequest.md) |  | |

### Return type

[**WebhookRead**](WebhookRead.md)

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


## deleteWebhookApiV1WebhooksWebhookIdDelete

> deleteWebhookApiV1WebhooksWebhookIdDelete(webhookId)

Delete Webhook

### Example

```ts
import {
  Configuration,
  WebhooksApi,
} from '@pulsegrid/sdk';
import type { DeleteWebhookApiV1WebhooksWebhookIdDeleteRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new WebhooksApi(config);

  const body = {
    // number
    webhookId: 56,
  } satisfies DeleteWebhookApiV1WebhooksWebhookIdDeleteRequest;

  try {
    const data = await api.deleteWebhookApiV1WebhooksWebhookIdDelete(body);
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
| **webhookId** | `number` |  | [Defaults to `undefined`] |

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


## listDeliveriesApiV1WebhooksWebhookIdDeliveriesGet

> Array&lt;WebhookDeliveryRead&gt; listDeliveriesApiV1WebhooksWebhookIdDeliveriesGet(webhookId, limit, status)

List Deliveries

### Example

```ts
import {
  Configuration,
  WebhooksApi,
} from '@pulsegrid/sdk';
import type { ListDeliveriesApiV1WebhooksWebhookIdDeliveriesGetRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new WebhooksApi(config);

  const body = {
    // number
    webhookId: 56,
    // number (optional)
    limit: 56,
    // string | Filter by status (delivered|retry_scheduled|failed|dead) (optional)
    status: status_example,
  } satisfies ListDeliveriesApiV1WebhooksWebhookIdDeliveriesGetRequest;

  try {
    const data = await api.listDeliveriesApiV1WebhooksWebhookIdDeliveriesGet(body);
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
| **webhookId** | `number` |  | [Defaults to `undefined`] |
| **limit** | `number` |  | [Optional] [Defaults to `50`] |
| **status** | `string` | Filter by status (delivered|retry_scheduled|failed|dead) | [Optional] [Defaults to `undefined`] |

### Return type

[**Array&lt;WebhookDeliveryRead&gt;**](WebhookDeliveryRead.md)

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


## listWebhooksApiV1WebhooksGet

> Array&lt;WebhookRead&gt; listWebhooksApiV1WebhooksGet()

List Webhooks

Issue #124: member-facing read — the endpoint URL is masked for everyone but a human writer role that configures the receiver (a write-scoped key\&#39;s synthetic admin membership is masked too).

### Example

```ts
import {
  Configuration,
  WebhooksApi,
} from '@pulsegrid/sdk';
import type { ListWebhooksApiV1WebhooksGetRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new WebhooksApi(config);

  try {
    const data = await api.listWebhooksApiV1WebhooksGet();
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

[**Array&lt;WebhookRead&gt;**](WebhookRead.md)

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


## retryDeliveryApiV1WebhooksWebhookIdDeliveriesDeliveryIdReplayPost

> WebhookDeliveryRead retryDeliveryApiV1WebhooksWebhookIdDeliveriesDeliveryIdReplayPost(webhookId, deliveryId)

Retry Delivery

Manually replay a terminal (&#x60;&#x60;failed&#x60;&#x60;/&#x60;&#x60;dead&#x60;&#x60;) delivery (V14.1).  Re-POSTs the stored payload verbatim as a fresh attempt (&#x60;&#x60;attempt &#x3D; max attempt in group + 1&#x60;&#x60;, same &#x60;&#x60;group_id&#x60;&#x60;) with the normal retry scheduling. Non-terminal rows (including &#x60;&#x60;retry_scheduled&#x60;&#x60; and already-&#x60;&#x60;delivered&#x60;&#x60; rows) are a 409 — a scheduled retry will fire on its own, and a delivered payload needs no replay. Issue #168: a row superseded by a higher attempt in its group is a 409 too — only the group\&#39;s *latest* attempt may be replayed, mirroring the worker sweep\&#39;s superseded guard (:func:&#x60;app.worker.retry_due_webhook_deliveries&#x60;), so an already-delivered logical delivery is never re-sent through an old &#x60;&#x60;failed&#x60;&#x60; row (the source row keeps its failed status forever, so the status check alone never rejects it).

### Example

```ts
import {
  Configuration,
  WebhooksApi,
} from '@pulsegrid/sdk';
import type { RetryDeliveryApiV1WebhooksWebhookIdDeliveriesDeliveryIdReplayPostRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new WebhooksApi(config);

  const body = {
    // number
    webhookId: 56,
    // number
    deliveryId: 56,
  } satisfies RetryDeliveryApiV1WebhooksWebhookIdDeliveriesDeliveryIdReplayPostRequest;

  try {
    const data = await api.retryDeliveryApiV1WebhooksWebhookIdDeliveriesDeliveryIdReplayPost(body);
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
| **webhookId** | `number` |  | [Defaults to `undefined`] |
| **deliveryId** | `number` |  | [Defaults to `undefined`] |

### Return type

[**WebhookDeliveryRead**](WebhookDeliveryRead.md)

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


## revealSecretApiV1WebhooksWebhookIdSecretGet

> WebhookSecret revealSecretApiV1WebhooksWebhookIdSecretGet(webhookId)

Reveal Secret

Full signing secret, fetched on demand (the list/create responses only ever carry &#x60;&#x60;secret_hint&#x60;&#x60;).  Issue #182: possession of the secret lets a caller forge validly signed deliveries to the endpoint, so every reveal appends an audit row (actor + webhook id + client ip) like the other credential lifecycle events. The secret value itself is never written to the audit log.

### Example

```ts
import {
  Configuration,
  WebhooksApi,
} from '@pulsegrid/sdk';
import type { RevealSecretApiV1WebhooksWebhookIdSecretGetRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new WebhooksApi(config);

  const body = {
    // number
    webhookId: 56,
  } satisfies RevealSecretApiV1WebhooksWebhookIdSecretGetRequest;

  try {
    const data = await api.revealSecretApiV1WebhooksWebhookIdSecretGet(body);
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
| **webhookId** | `number` |  | [Defaults to `undefined`] |

### Return type

[**WebhookSecret**](WebhookSecret.md)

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


## testWebhookApiV1WebhooksWebhookIdTestPost

> WebhookTestResult testWebhookApiV1WebhooksWebhookIdTestPost(webhookId)

Test Webhook

### Example

```ts
import {
  Configuration,
  WebhooksApi,
} from '@pulsegrid/sdk';
import type { TestWebhookApiV1WebhooksWebhookIdTestPostRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new WebhooksApi(config);

  const body = {
    // number
    webhookId: 56,
  } satisfies TestWebhookApiV1WebhooksWebhookIdTestPostRequest;

  try {
    const data = await api.testWebhookApiV1WebhooksWebhookIdTestPost(body);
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
| **webhookId** | `number` |  | [Defaults to `undefined`] |

### Return type

[**WebhookTestResult**](WebhookTestResult.md)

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


## updateWebhookApiV1WebhooksWebhookIdPatch

> WebhookRead updateWebhookApiV1WebhooksWebhookIdPatch(webhookId, webhookPatchRequest)

Update Webhook

### Example

```ts
import {
  Configuration,
  WebhooksApi,
} from '@pulsegrid/sdk';
import type { UpdateWebhookApiV1WebhooksWebhookIdPatchRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new WebhooksApi(config);

  const body = {
    // number
    webhookId: 56,
    // WebhookPatchRequest
    webhookPatchRequest: ...,
  } satisfies UpdateWebhookApiV1WebhooksWebhookIdPatchRequest;

  try {
    const data = await api.updateWebhookApiV1WebhooksWebhookIdPatch(body);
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
| **webhookId** | `number` |  | [Defaults to `undefined`] |
| **webhookPatchRequest** | [WebhookPatchRequest](WebhookPatchRequest.md) |  | |

### Return type

[**WebhookRead**](WebhookRead.md)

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

