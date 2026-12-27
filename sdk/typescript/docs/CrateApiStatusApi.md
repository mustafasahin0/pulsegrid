# CrateApiStatusApi

All URIs are relative to *http://localhost*

| Method | HTTP request | Description |
|------------- | ------------- | -------------|
| [**confirmSubscription**](CrateApiStatusApi.md#confirmsubscription) | **GET** /api/v1/status/{slug}/subscribe/confirm |  |
| [**publicStatusCalendar**](CrateApiStatusApi.md#publicstatuscalendar) | **GET** /api/v1/public/status/{slug}/calendar |  |
| [**publicStatusHistory**](CrateApiStatusApi.md#publicstatushistory) | **GET** /api/v1/public/status/{slug}/history |  |
| [**publicStatusMaintenance**](CrateApiStatusApi.md#publicstatusmaintenance) | **GET** /api/v1/public/status/{slug}/maintenance |  |
| [**publicStatusMaintenanceIcs**](CrateApiStatusApi.md#publicstatusmaintenanceics) | **GET** /api/v1/public/status/{slug}/maintenance.ics |  |
| [**publicStatusPage**](CrateApiStatusApi.md#publicstatuspage) | **GET** /api/v1/status/{slug} |  |
| [**statusBadge**](CrateApiStatusApi.md#statusbadge) | **GET** /api/v1/status/{slug}/badge.svg |  |
| [**statusFeed**](CrateApiStatusApi.md#statusfeed) | **GET** /api/v1/status/{slug}/feed.xml |  |
| [**statusHistoryJson**](CrateApiStatusApi.md#statushistoryjson) | **GET** /api/v1/status/{slug}/history.json |  |
| [**statusSubscribe**](CrateApiStatusApi.md#statussubscribe) | **POST** /api/v1/status/{slug}/subscribe |  |
| [**statusUnsubscribe**](CrateApiStatusApi.md#statusunsubscribe) | **GET** /api/v1/status/{slug}/unsubscribe |  |



## confirmSubscription

> SubscribeResponse confirmSubscription(slug, token)



### Example

```ts
import {
  Configuration,
  CrateApiStatusApi,
} from '@pulsegrid/sdk';
import type { ConfirmSubscriptionRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const api = new CrateApiStatusApi();

  const body = {
    // string | Tenant status page slug
    slug: slug_example,
    // string | Confirmation token from the email
    token: token_example,
  } satisfies ConfirmSubscriptionRequest;

  try {
    const data = await api.confirmSubscription(body);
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
| **slug** | `string` | Tenant status page slug | [Defaults to `undefined`] |
| **token** | `string` | Confirmation token from the email | [Defaults to `undefined`] |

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
| **200** | Subscription confirmed |  -  |
| **404** | Invalid confirmation token |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## publicStatusCalendar

> StatusCalendarResponse publicStatusCalendar(slug, days)



### Example

```ts
import {
  Configuration,
  CrateApiStatusApi,
} from '@pulsegrid/sdk';
import type { PublicStatusCalendarRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const api = new CrateApiStatusApi();

  const body = {
    // string | Tenant status page slug
    slug: slug_example,
    // number | Calendar window in days (1-365, default 90) (optional)
    days: 789,
  } satisfies PublicStatusCalendarRequest;

  try {
    const data = await api.publicStatusCalendar(body);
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
| **slug** | `string` | Tenant status page slug | [Defaults to `undefined`] |
| **days** | `number` | Calendar window in days (1-365, default 90) | [Optional] [Defaults to `undefined`] |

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
| **200** | Per-day uptime calendar |  -  |
| **404** | Status page not found |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## publicStatusHistory

> StatusHistoryResponse publicStatusHistory(slug, months)



### Example

```ts
import {
  Configuration,
  CrateApiStatusApi,
} from '@pulsegrid/sdk';
import type { PublicStatusHistoryRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const api = new CrateApiStatusApi();

  const body = {
    // string | Tenant status page slug
    slug: slug_example,
    // number | Calendar months of archive (1-12, default 3) (optional)
    months: 789,
  } satisfies PublicStatusHistoryRequest;

  try {
    const data = await api.publicStatusHistory(body);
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
| **slug** | `string` | Tenant status page slug | [Defaults to `undefined`] |
| **months** | `number` | Calendar months of archive (1-12, default 3) | [Optional] [Defaults to `undefined`] |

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
| **200** | Incident history archive |  -  |
| **404** | Status page not found |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## publicStatusMaintenance

> Array&lt;StatusUpcomingMaintenance&gt; publicStatusMaintenance(slug, days)



### Example

```ts
import {
  Configuration,
  CrateApiStatusApi,
} from '@pulsegrid/sdk';
import type { PublicStatusMaintenanceRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const api = new CrateApiStatusApi();

  const body = {
    // string | Tenant status page slug
    slug: slug_example,
    // number | Look-ahead window in days (1-90, default 30) (optional)
    days: 789,
  } satisfies PublicStatusMaintenanceRequest;

  try {
    const data = await api.publicStatusMaintenance(body);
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
| **slug** | `string` | Tenant status page slug | [Defaults to `undefined`] |
| **days** | `number` | Look-ahead window in days (1-90, default 30) | [Optional] [Defaults to `undefined`] |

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
| **200** | Public maintenance windows |  -  |
| **404** | Status page not found |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## publicStatusMaintenanceIcs

> string publicStatusMaintenanceIcs(slug)



### Example

```ts
import {
  Configuration,
  CrateApiStatusApi,
} from '@pulsegrid/sdk';
import type { PublicStatusMaintenanceIcsRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const api = new CrateApiStatusApi();

  const body = {
    // string | Tenant status page slug
    slug: slug_example,
  } satisfies PublicStatusMaintenanceIcsRequest;

  try {
    const data = await api.publicStatusMaintenanceIcs(body);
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
| **slug** | `string` | Tenant status page slug | [Defaults to `undefined`] |

### Return type

**string**

### Authorization

No authorization required

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: `text/plain`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | RFC 5545 maintenance calendar feed |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## publicStatusPage

> StatusPageResponse publicStatusPage(slug)



### Example

```ts
import {
  Configuration,
  CrateApiStatusApi,
} from '@pulsegrid/sdk';
import type { PublicStatusPageRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const api = new CrateApiStatusApi();

  const body = {
    // string | Tenant status page slug
    slug: slug_example,
  } satisfies PublicStatusPageRequest;

  try {
    const data = await api.publicStatusPage(body);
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
| **slug** | `string` | Tenant status page slug | [Defaults to `undefined`] |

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
| **200** | Public status page payload |  -  |
| **404** | Status page not found |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## statusBadge

> string statusBadge(slug)



### Example

```ts
import {
  Configuration,
  CrateApiStatusApi,
} from '@pulsegrid/sdk';
import type { StatusBadgeRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const api = new CrateApiStatusApi();

  const body = {
    // string | Tenant status page slug
    slug: slug_example,
  } satisfies StatusBadgeRequest;

  try {
    const data = await api.statusBadge(body);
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
| **slug** | `string` | Tenant status page slug | [Defaults to `undefined`] |

### Return type

**string**

### Authorization

No authorization required

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: `text/plain`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | SVG uptime badge |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## statusFeed

> string statusFeed(slug)



### Example

```ts
import {
  Configuration,
  CrateApiStatusApi,
} from '@pulsegrid/sdk';
import type { StatusFeedRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const api = new CrateApiStatusApi();

  const body = {
    // string | Tenant status page slug
    slug: slug_example,
  } satisfies StatusFeedRequest;

  try {
    const data = await api.statusFeed(body);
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
| **slug** | `string` | Tenant status page slug | [Defaults to `undefined`] |

### Return type

**string**

### Authorization

No authorization required

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: `text/plain`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | RSS 2.0 feed |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## statusHistoryJson

> StatusHistoryResponse statusHistoryJson(slug, months)



### Example

```ts
import {
  Configuration,
  CrateApiStatusApi,
} from '@pulsegrid/sdk';
import type { StatusHistoryJsonRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const api = new CrateApiStatusApi();

  const body = {
    // string | Tenant status page slug
    slug: slug_example,
    // number | Calendar months of archive (1-12, default 3) (optional)
    months: 789,
  } satisfies StatusHistoryJsonRequest;

  try {
    const data = await api.statusHistoryJson(body);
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
| **slug** | `string` | Tenant status page slug | [Defaults to `undefined`] |
| **months** | `number` | Calendar months of archive (1-12, default 3) | [Optional] [Defaults to `undefined`] |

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
| **200** | Incident history archive (JSON mirror) |  -  |
| **404** | Status page not found |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## statusSubscribe

> SubscribeResponse statusSubscribe(slug, body)



### Example

```ts
import {
  Configuration,
  CrateApiStatusApi,
} from '@pulsegrid/sdk';
import type { StatusSubscribeRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const api = new CrateApiStatusApi();

  const body = {
    // string | Tenant status page slug
    slug: slug_example,
    // any | SubscribeRequest
    body: ...,
  } satisfies StatusSubscribeRequest;

  try {
    const data = await api.statusSubscribe(body);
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
| **slug** | `string` | Tenant status page slug | [Defaults to `undefined`] |
| **body** | `any` | SubscribeRequest | |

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
| **200** | Already subscribed |  -  |
| **201** | Confirmation sent |  -  |
| **404** | Status page not found |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## statusUnsubscribe

> UnsubscribeResponse statusUnsubscribe(slug, token)



### Example

```ts
import {
  Configuration,
  CrateApiStatusApi,
} from '@pulsegrid/sdk';
import type { StatusUnsubscribeRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const api = new CrateApiStatusApi();

  const body = {
    // string | Tenant status page slug
    slug: slug_example,
    // string | Unsubscribe token
    token: token_example,
  } satisfies StatusUnsubscribeRequest;

  try {
    const data = await api.statusUnsubscribe(body);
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
| **slug** | `string` | Tenant status page slug | [Defaults to `undefined`] |
| **token** | `string` | Unsubscribe token | [Defaults to `undefined`] |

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
| **200** | Unsubscribed |  -  |
| **404** | Invalid unsubscribe token |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)

