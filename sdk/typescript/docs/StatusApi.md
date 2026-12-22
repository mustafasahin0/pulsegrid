# StatusApi

All URIs are relative to *http://localhost*

| Method | HTTP request | Description |
|------------- | ------------- | -------------|
| [**confirmSubscriptionApiV1StatusSlugSubscribeConfirmGet**](StatusApi.md#confirmsubscriptionapiv1statusslugsubscribeconfirmget) | **GET** /api/v1/status/{slug}/subscribe/confirm | Confirm Subscription |
| [**publicStatusCalendarApiV1PublicStatusSlugCalendarGet**](StatusApi.md#publicstatuscalendarapiv1publicstatusslugcalendarget) | **GET** /api/v1/public/status/{slug}/calendar | Public Status Calendar |
| [**publicStatusHistoryApiV1PublicStatusSlugHistoryGet**](StatusApi.md#publicstatushistoryapiv1publicstatusslughistoryget) | **GET** /api/v1/public/status/{slug}/history | Public Status History |
| [**publicStatusMaintenanceApiV1PublicStatusSlugMaintenanceGet**](StatusApi.md#publicstatusmaintenanceapiv1publicstatusslugmaintenanceget) | **GET** /api/v1/public/status/{slug}/maintenance | Public Status Maintenance |
| [**publicStatusPageApiV1StatusSlugGet**](StatusApi.md#publicstatuspageapiv1statusslugget) | **GET** /api/v1/status/{slug} | Public Status Page |
| [**subscribeApiV1StatusSlugSubscribePost**](StatusApi.md#subscribeapiv1statusslugsubscribepost) | **POST** /api/v1/status/{slug}/subscribe | Subscribe |
| [**unsubscribeApiV1StatusSlugUnsubscribeGet**](StatusApi.md#unsubscribeapiv1statusslugunsubscribeget) | **GET** /api/v1/status/{slug}/unsubscribe | Unsubscribe |



## confirmSubscriptionApiV1StatusSlugSubscribeConfirmGet

> SubscribeResponse confirmSubscriptionApiV1StatusSlugSubscribeConfirmGet(slug, token)

Confirm Subscription

Issue #98 double opt-in: activate a pending email subscription.  GET with the single-use token from the confirmation email (mirrors the legacy GET unsubscribe so the link is clickable from any mail client, regardless of which subscribe endpoint created the row). The token is consumed on success — a replay 404s — and unsubscribing clears it, so a stale link can never undo an opt-out.

### Example

```ts
import {
  Configuration,
  StatusApi,
} from '@pulsegrid/sdk';
import type { ConfirmSubscriptionApiV1StatusSlugSubscribeConfirmGetRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const api = new StatusApi();

  const body = {
    // string
    slug: slug_example,
    // string
    token: token_example,
  } satisfies ConfirmSubscriptionApiV1StatusSlugSubscribeConfirmGetRequest;

  try {
    const data = await api.confirmSubscriptionApiV1StatusSlugSubscribeConfirmGet(body);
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
| **slug** | `string` |  | [Defaults to `undefined`] |
| **token** | `string` |  | [Defaults to `undefined`] |

### Return type

[**SubscribeResponse**](SubscribeResponse.md)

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


## publicStatusCalendarApiV1PublicStatusSlugCalendarGet

> StatusCalendarResponse publicStatusCalendarApiV1PublicStatusSlugCalendarGet(slug, days)

Public Status Calendar

Per-day uptime percent &amp; worst status per component (V11.4) — public.

### Example

```ts
import {
  Configuration,
  StatusApi,
} from '@pulsegrid/sdk';
import type { PublicStatusCalendarApiV1PublicStatusSlugCalendarGetRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const api = new StatusApi();

  const body = {
    // string
    slug: slug_example,
    // number (optional)
    days: 56,
  } satisfies PublicStatusCalendarApiV1PublicStatusSlugCalendarGetRequest;

  try {
    const data = await api.publicStatusCalendarApiV1PublicStatusSlugCalendarGet(body);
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
| **slug** | `string` |  | [Defaults to `undefined`] |
| **days** | `number` |  | [Optional] [Defaults to `90`] |

### Return type

[**StatusCalendarResponse**](StatusCalendarResponse.md)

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


## publicStatusHistoryApiV1PublicStatusSlugHistoryGet

> StatusHistoryResponse publicStatusHistoryApiV1PublicStatusSlugHistoryGet(slug, months)

Public Status History

Incident archive grouped by calendar month (V11.4) — public, no auth.  Bounded per issue #188: at most &#x60;&#x60;HISTORY_INCIDENT_LIMIT&#x60;&#x60; incidents and &#x60;&#x60;HISTORY_UPDATE_LIMIT&#x60;&#x60; public updates, &#x60;&#x60;truncated&#x3D;true&#x60;&#x60; when entries were dropped. Short-cached like the mirror/feed/badge to blunt repeated unauthenticated loads.

### Example

```ts
import {
  Configuration,
  StatusApi,
} from '@pulsegrid/sdk';
import type { PublicStatusHistoryApiV1PublicStatusSlugHistoryGetRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const api = new StatusApi();

  const body = {
    // string
    slug: slug_example,
    // number (optional)
    months: 56,
  } satisfies PublicStatusHistoryApiV1PublicStatusSlugHistoryGetRequest;

  try {
    const data = await api.publicStatusHistoryApiV1PublicStatusSlugHistoryGet(body);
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
| **slug** | `string` |  | [Defaults to `undefined`] |
| **months** | `number` |  | [Optional] [Defaults to `3`] |

### Return type

[**StatusHistoryResponse**](StatusHistoryResponse.md)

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


## publicStatusMaintenanceApiV1PublicStatusSlugMaintenanceGet

> Array&lt;StatusUpcomingMaintenance&gt; publicStatusMaintenanceApiV1PublicStatusSlugMaintenanceGet(slug, days)

Public Status Maintenance

Public maintenance windows intersecting [now, now+days] (V13.2).  Includes windows active right now. Org derived from the slug; other orgs\&#39; windows never appear.

### Example

```ts
import {
  Configuration,
  StatusApi,
} from '@pulsegrid/sdk';
import type { PublicStatusMaintenanceApiV1PublicStatusSlugMaintenanceGetRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const api = new StatusApi();

  const body = {
    // string
    slug: slug_example,
    // number | Look-ahead window in days (1-90) (optional)
    days: 56,
  } satisfies PublicStatusMaintenanceApiV1PublicStatusSlugMaintenanceGetRequest;

  try {
    const data = await api.publicStatusMaintenanceApiV1PublicStatusSlugMaintenanceGet(body);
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
| **slug** | `string` |  | [Defaults to `undefined`] |
| **days** | `number` | Look-ahead window in days (1-90) | [Optional] [Defaults to `30`] |

### Return type

[**Array&lt;StatusUpcomingMaintenance&gt;**](StatusUpcomingMaintenance.md)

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


## publicStatusPageApiV1StatusSlugGet

> StatusPageResponse publicStatusPageApiV1StatusSlugGet(slug)

Public Status Page

Public status-page payload for one tenant slug — no auth.  Bounded per issue #193: at most &#x60;&#x60;STATUS_PAGE_OPEN_INCIDENT_LIMIT&#x60;&#x60; open and &#x60;&#x60;STATUS_PAGE_RESOLVED_INCIDENT_LIMIT&#x60;&#x60; recently-resolved incidents, and &#x60;&#x60;STATUS_PAGE_UPDATE_LIMIT&#x60;&#x60; public timeline updates in total, with &#x60;&#x60;truncated&#x3D;true&#x60;&#x60; whenever entries were dropped. Short-cached like the badge/feed/history routes to blunt repeated unauthenticated loads.

### Example

```ts
import {
  Configuration,
  StatusApi,
} from '@pulsegrid/sdk';
import type { PublicStatusPageApiV1StatusSlugGetRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const api = new StatusApi();

  const body = {
    // string
    slug: slug_example,
  } satisfies PublicStatusPageApiV1StatusSlugGetRequest;

  try {
    const data = await api.publicStatusPageApiV1StatusSlugGet(body);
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
| **slug** | `string` |  | [Defaults to `undefined`] |

### Return type

[**StatusPageResponse**](StatusPageResponse.md)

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


## subscribeApiV1StatusSlugSubscribePost

> SubscribeResponse subscribeApiV1StatusSlugSubscribePost(slug, subscribeRequest)

Subscribe

### Example

```ts
import {
  Configuration,
  StatusApi,
} from '@pulsegrid/sdk';
import type { SubscribeApiV1StatusSlugSubscribePostRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const api = new StatusApi();

  const body = {
    // string
    slug: slug_example,
    // SubscribeRequest
    subscribeRequest: ...,
  } satisfies SubscribeApiV1StatusSlugSubscribePostRequest;

  try {
    const data = await api.subscribeApiV1StatusSlugSubscribePost(body);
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
| **slug** | `string` |  | [Defaults to `undefined`] |
| **subscribeRequest** | [SubscribeRequest](SubscribeRequest.md) |  | |

### Return type

[**SubscribeResponse**](SubscribeResponse.md)

### Authorization

No authorization required

### HTTP request headers

- **Content-Type**: `application/json`
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **201** | Successful Response |  -  |
| **422** | Validation Error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## unsubscribeApiV1StatusSlugUnsubscribeGet

> UnsubscribeResponse unsubscribeApiV1StatusSlugUnsubscribeGet(slug, token)

Unsubscribe

### Example

```ts
import {
  Configuration,
  StatusApi,
} from '@pulsegrid/sdk';
import type { UnsubscribeApiV1StatusSlugUnsubscribeGetRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const api = new StatusApi();

  const body = {
    // string
    slug: slug_example,
    // string
    token: token_example,
  } satisfies UnsubscribeApiV1StatusSlugUnsubscribeGetRequest;

  try {
    const data = await api.unsubscribeApiV1StatusSlugUnsubscribeGet(body);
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
| **slug** | `string` |  | [Defaults to `undefined`] |
| **token** | `string` |  | [Defaults to `undefined`] |

### Return type

[**UnsubscribeResponse**](UnsubscribeResponse.md)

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

