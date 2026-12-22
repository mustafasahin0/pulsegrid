# BillingApi

All URIs are relative to *http://localhost*

| Method | HTTP request | Description |
|------------- | ------------- | -------------|
| [**createCheckoutApiV1BillingCheckoutPost**](BillingApi.md#createcheckoutapiv1billingcheckoutpost) | **POST** /api/v1/billing/checkout | Create Checkout |
| [**createPortalSessionApiV1BillingPortalPost**](BillingApi.md#createportalsessionapiv1billingportalpost) | **POST** /api/v1/billing/portal | Create Portal Session |
| [**getSubscriptionApiV1BillingSubscriptionGet**](BillingApi.md#getsubscriptionapiv1billingsubscriptionget) | **GET** /api/v1/billing/subscription | Get Subscription |
| [**listPlansApiV1BillingPlansGet**](BillingApi.md#listplansapiv1billingplansget) | **GET** /api/v1/billing/plans | List Plans |
| [**stripeWebhookApiV1BillingWebhookPost**](BillingApi.md#stripewebhookapiv1billingwebhookpost) | **POST** /api/v1/billing/webhook | Stripe Webhook |



## createCheckoutApiV1BillingCheckoutPost

> CheckoutResponse createCheckoutApiV1BillingCheckoutPost(checkoutRequest)

Create Checkout

Start a Stripe-hosted Checkout Session for a paid plan.  Returns only the hosted-page &#x60;&#x60;url&#x60;&#x60;; no plan changes happen client-side — the webhook is the only grant path.

### Example

```ts
import {
  Configuration,
  BillingApi,
} from '@pulsegrid/sdk';
import type { CreateCheckoutApiV1BillingCheckoutPostRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new BillingApi(config);

  const body = {
    // CheckoutRequest
    checkoutRequest: ...,
  } satisfies CreateCheckoutApiV1BillingCheckoutPostRequest;

  try {
    const data = await api.createCheckoutApiV1BillingCheckoutPost(body);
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
| **checkoutRequest** | [CheckoutRequest](CheckoutRequest.md) |  | |

### Return type

[**CheckoutResponse**](CheckoutResponse.md)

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


## createPortalSessionApiV1BillingPortalPost

> PortalSessionResponse createPortalSessionApiV1BillingPortalPost()

Create Portal Session

Open the Stripe-hosted Billing Portal for the caller\&#39;s org.  Returns only the hosted-page &#x60;&#x60;url&#x60;&#x60;. Unconfigured Stripe fails closed (503); an org without a Stripe customer yet is 409 (not a misconfiguration). The customer id is resolved from the caller\&#39;s own billing row — never a client-supplied value.

### Example

```ts
import {
  Configuration,
  BillingApi,
} from '@pulsegrid/sdk';
import type { CreatePortalSessionApiV1BillingPortalPostRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new BillingApi(config);

  try {
    const data = await api.createPortalSessionApiV1BillingPortalPost();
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

[**PortalSessionResponse**](PortalSessionResponse.md)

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


## getSubscriptionApiV1BillingSubscriptionGet

> BillingSubscriptionRead getSubscriptionApiV1BillingSubscriptionGet()

Get Subscription

The org\&#39;s billing row plus live member count; no Stripe call.

### Example

```ts
import {
  Configuration,
  BillingApi,
} from '@pulsegrid/sdk';
import type { GetSubscriptionApiV1BillingSubscriptionGetRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new BillingApi(config);

  try {
    const data = await api.getSubscriptionApiV1BillingSubscriptionGet();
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

[**BillingSubscriptionRead**](BillingSubscriptionRead.md)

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


## listPlansApiV1BillingPlansGet

> Array&lt;BillingPlanRead&gt; listPlansApiV1BillingPlansGet()

List Plans

The config-defined plan catalog; no Stripe call is made.

### Example

```ts
import {
  Configuration,
  BillingApi,
} from '@pulsegrid/sdk';
import type { ListPlansApiV1BillingPlansGetRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new BillingApi(config);

  try {
    const data = await api.listPlansApiV1BillingPlansGet();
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

[**Array&lt;BillingPlanRead&gt;**](BillingPlanRead.md)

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


## stripeWebhookApiV1BillingWebhookPost

> { [key: string]: string | null; } stripeWebhookApiV1BillingWebhookPost()

Stripe Webhook

Unauthenticated, signature-verified Stripe event ingestion.  Verify-before-parse over the raw body; idempotent per event id via the &#x60;&#x60;stripe_webhook_events&#x60;&#x60; ledger; unknown event types are acknowledged as no-ops. Never logs the body, signature, or secrets.

### Example

```ts
import {
  Configuration,
  BillingApi,
} from '@pulsegrid/sdk';
import type { StripeWebhookApiV1BillingWebhookPostRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const api = new BillingApi();

  try {
    const data = await api.stripeWebhookApiV1BillingWebhookPost();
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

**{ [key: string]: string | null; }**

### Authorization

No authorization required

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Successful Response |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)

