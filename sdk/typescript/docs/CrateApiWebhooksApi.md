# CrateApiWebhooksApi

All URIs are relative to *http://localhost*

| Method | HTTP request | Description |
|------------- | ------------- | -------------|
| [**createWebhook**](CrateApiWebhooksApi.md#createwebhook) | **POST** /api/v1/webhooks |  |
| [**deleteWebhook**](CrateApiWebhooksApi.md#deletewebhook) | **DELETE** /api/v1/webhooks/{webhook_id} |  |
| [**listWebhookDeliveries**](CrateApiWebhooksApi.md#listwebhookdeliveries) | **GET** /api/v1/webhooks/{webhook_id}/deliveries |  |
| [**listWebhooks**](CrateApiWebhooksApi.md#listwebhooks) | **GET** /api/v1/webhooks |  |
| [**retryWebhookDelivery**](CrateApiWebhooksApi.md#retrywebhookdelivery) | **POST** /api/v1/webhooks/{webhook_id}/deliveries/{delivery_id}/replay |  |
| [**revealWebhookSecret**](CrateApiWebhooksApi.md#revealwebhooksecret) | **GET** /api/v1/webhooks/{webhook_id}/secret |  |
| [**testWebhook**](CrateApiWebhooksApi.md#testwebhook) | **POST** /api/v1/webhooks/{webhook_id}/test |  |
| [**updateWebhook**](CrateApiWebhooksApi.md#updatewebhook) | **PATCH** /api/v1/webhooks/{webhook_id} |  |



## createWebhook

> WebhookRead createWebhook(body)



### Example

```ts
import {
  Configuration,
  CrateApiWebhooksApi,
} from '@pulsegrid/sdk';
import type { CreateWebhookRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const api = new CrateApiWebhooksApi();

  const body = {
    // any | WebhookCreateRequest
    body: ...,
  } satisfies CreateWebhookRequest;

  try {
    const data = await api.createWebhook(body);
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
| **body** | `any` | WebhookCreateRequest | |

### Return type

[**WebhookRead**](WebhookRead.md)

### Authorization

No authorization required

### HTTP request headers

- **Content-Type**: `application/json`
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **201** | Created webhook |  -  |
| **401** | Unauthorized |  -  |
| **403** | Requires role: owner, admin |  -  |
| **422** | Validation error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## deleteWebhook

> deleteWebhook(webhookId)



### Example

```ts
import {
  Configuration,
  CrateApiWebhooksApi,
} from '@pulsegrid/sdk';
import type { DeleteWebhookRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const api = new CrateApiWebhooksApi();

  const body = {
    // number | Webhook id
    webhookId: 56,
  } satisfies DeleteWebhookRequest;

  try {
    const data = await api.deleteWebhook(body);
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
| **webhookId** | `number` | Webhook id | [Defaults to `undefined`] |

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
| **204** | Webhook deleted |  -  |
| **401** | Unauthorized |  -  |
| **403** | Requires role: owner, admin |  -  |
| **404** | Webhook not found |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## listWebhookDeliveries

> Array&lt;WebhookDeliveryRead&gt; listWebhookDeliveries(webhookId)



### Example

```ts
import {
  Configuration,
  CrateApiWebhooksApi,
} from '@pulsegrid/sdk';
import type { ListWebhookDeliveriesRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const api = new CrateApiWebhooksApi();

  const body = {
    // number | Webhook id
    webhookId: 56,
  } satisfies ListWebhookDeliveriesRequest;

  try {
    const data = await api.listWebhookDeliveries(body);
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
| **webhookId** | `number` | Webhook id | [Defaults to `undefined`] |

### Return type

[**Array&lt;WebhookDeliveryRead&gt;**](WebhookDeliveryRead.md)

### Authorization

No authorization required

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Delivery attempts for the webhook |  -  |
| **401** | Unauthorized |  -  |
| **404** | Webhook not found |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## listWebhooks

> Array&lt;WebhookRead&gt; listWebhooks()



### Example

```ts
import {
  Configuration,
  CrateApiWebhooksApi,
} from '@pulsegrid/sdk';
import type { ListWebhooksRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: ApiKeyHeader
    apiKey: "YOUR API KEY",
    // Configure HTTP bearer authorization: bearer_auth
    accessToken: "YOUR BEARER TOKEN",
  });
  const api = new CrateApiWebhooksApi(config);

  try {
    const data = await api.listWebhooks();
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

[ApiKeyHeader](../README.md#ApiKeyHeader), [bearer_auth](../README.md#bearer_auth)

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Webhooks for the current org |  -  |
| **401** | Unauthorized |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## retryWebhookDelivery

> WebhookDeliveryRead retryWebhookDelivery(webhookId, deliveryId)



### Example

```ts
import {
  Configuration,
  CrateApiWebhooksApi,
} from '@pulsegrid/sdk';
import type { RetryWebhookDeliveryRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const api = new CrateApiWebhooksApi();

  const body = {
    // number | Webhook id
    webhookId: 56,
    // number | Delivery id
    deliveryId: 56,
  } satisfies RetryWebhookDeliveryRequest;

  try {
    const data = await api.retryWebhookDelivery(body);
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
| **webhookId** | `number` | Webhook id | [Defaults to `undefined`] |
| **deliveryId** | `number` | Delivery id | [Defaults to `undefined`] |

### Return type

[**WebhookDeliveryRead**](WebhookDeliveryRead.md)

### Authorization

No authorization required

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Replayed delivery attempt |  -  |
| **401** | Unauthorized |  -  |
| **403** | Requires role: owner, admin |  -  |
| **404** | Webhook or delivery not found |  -  |
| **409** | Delivery cannot be replayed |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## revealWebhookSecret

> WebhookSecret revealWebhookSecret(webhookId)



### Example

```ts
import {
  Configuration,
  CrateApiWebhooksApi,
} from '@pulsegrid/sdk';
import type { RevealWebhookSecretRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const api = new CrateApiWebhooksApi();

  const body = {
    // number | Webhook id
    webhookId: 56,
  } satisfies RevealWebhookSecretRequest;

  try {
    const data = await api.revealWebhookSecret(body);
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
| **webhookId** | `number` | Webhook id | [Defaults to `undefined`] |

### Return type

[**WebhookSecret**](WebhookSecret.md)

### Authorization

No authorization required

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Full signing secret |  -  |
| **401** | Unauthorized |  -  |
| **403** | Requires role: owner, admin, or human principal |  -  |
| **404** | Webhook not found |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## testWebhook

> WebhookTestResult testWebhook(webhookId)



### Example

```ts
import {
  Configuration,
  CrateApiWebhooksApi,
} from '@pulsegrid/sdk';
import type { TestWebhookRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const api = new CrateApiWebhooksApi();

  const body = {
    // number | Webhook id
    webhookId: 56,
  } satisfies TestWebhookRequest;

  try {
    const data = await api.testWebhook(body);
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
| **webhookId** | `number` | Webhook id | [Defaults to `undefined`] |

### Return type

[**WebhookTestResult**](WebhookTestResult.md)

### Authorization

No authorization required

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Test delivery result |  -  |
| **401** | Unauthorized |  -  |
| **403** | Requires role: owner, admin |  -  |
| **404** | Webhook not found |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## updateWebhook

> WebhookRead updateWebhook(webhookId, body)



### Example

```ts
import {
  Configuration,
  CrateApiWebhooksApi,
} from '@pulsegrid/sdk';
import type { UpdateWebhookRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const api = new CrateApiWebhooksApi();

  const body = {
    // number | Webhook id
    webhookId: 56,
    // any | WebhookPatchRequest
    body: ...,
  } satisfies UpdateWebhookRequest;

  try {
    const data = await api.updateWebhook(body);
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
| **webhookId** | `number` | Webhook id | [Defaults to `undefined`] |
| **body** | `any` | WebhookPatchRequest | |

### Return type

[**WebhookRead**](WebhookRead.md)

### Authorization

No authorization required

### HTTP request headers

- **Content-Type**: `application/json`
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Updated webhook |  -  |
| **401** | Unauthorized |  -  |
| **403** | Requires role: owner, admin |  -  |
| **404** | Webhook not found |  -  |
| **422** | Validation error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)

