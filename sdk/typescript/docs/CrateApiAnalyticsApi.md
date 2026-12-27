# CrateApiAnalyticsApi

All URIs are relative to *http://localhost*

| Method | HTTP request | Description |
|------------- | ------------- | -------------|
| [**analyticsAlertFatigue**](CrateApiAnalyticsApi.md#analyticsalertfatigue) | **GET** /api/v1/analytics/alert-fatigue |  |
| [**analyticsDeadLetterDeliveries**](CrateApiAnalyticsApi.md#analyticsdeadletterdeliveries) | **GET** /api/v1/analytics/deliveries/dead-letter |  |
| [**analyticsDeliveryHealth**](CrateApiAnalyticsApi.md#analyticsdeliveryhealth) | **GET** /api/v1/analytics/delivery-health |  |
| [**analyticsExportAlertFatigueCsv**](CrateApiAnalyticsApi.md#analyticsexportalertfatiguecsv) | **GET** /api/v1/analytics/alert-fatigue/export.csv |  |
| [**analyticsExportDeliveryHealthCsv**](CrateApiAnalyticsApi.md#analyticsexportdeliveryhealthcsv) | **GET** /api/v1/analytics/delivery-health/export.csv |  |



## analyticsAlertFatigue

> AlertFatigueReport analyticsAlertFatigue(days)



### Example

```ts
import {
  Configuration,
  CrateApiAnalyticsApi,
} from '@pulsegrid/sdk';
import type { AnalyticsAlertFatigueRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: ApiKeyHeader
    apiKey: "YOUR API KEY",
    // Configure HTTP bearer authorization: bearer_auth
    accessToken: "YOUR BEARER TOKEN",
  });
  const api = new CrateApiAnalyticsApi(config);

  const body = {
    // number | Trailing window in days (1-365, default 30) (optional)
    days: 789,
  } satisfies AnalyticsAlertFatigueRequest;

  try {
    const data = await api.analyticsAlertFatigue(body);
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
| **days** | `number` | Trailing window in days (1-365, default 30) | [Optional] [Defaults to `undefined`] |

### Return type

[**AlertFatigueReport**](AlertFatigueReport.md)

### Authorization

[ApiKeyHeader](../README.md#ApiKeyHeader), [bearer_auth](../README.md#bearer_auth)

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Alert-fatigue report |  -  |
| **401** | Unauthorized |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## analyticsDeadLetterDeliveries

> Array&lt;DeadLetterItem&gt; analyticsDeadLetterDeliveries(limit)



### Example

```ts
import {
  Configuration,
  CrateApiAnalyticsApi,
} from '@pulsegrid/sdk';
import type { AnalyticsDeadLetterDeliveriesRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: ApiKeyHeader
    apiKey: "YOUR API KEY",
    // Configure HTTP bearer authorization: bearer_auth
    accessToken: "YOUR BEARER TOKEN",
  });
  const api = new CrateApiAnalyticsApi(config);

  const body = {
    // number | Max items (1-200, default 50) (optional)
    limit: 789,
  } satisfies AnalyticsDeadLetterDeliveriesRequest;

  try {
    const data = await api.analyticsDeadLetterDeliveries(body);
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
| **limit** | `number` | Max items (1-200, default 50) | [Optional] [Defaults to `undefined`] |

### Return type

[**Array&lt;DeadLetterItem&gt;**](DeadLetterItem.md)

### Authorization

[ApiKeyHeader](../README.md#ApiKeyHeader), [bearer_auth](../README.md#bearer_auth)

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Dead-letter queue, newest first |  -  |
| **401** | Unauthorized |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## analyticsDeliveryHealth

> DeliveryHealthReport analyticsDeliveryHealth(days)



### Example

```ts
import {
  Configuration,
  CrateApiAnalyticsApi,
} from '@pulsegrid/sdk';
import type { AnalyticsDeliveryHealthRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: ApiKeyHeader
    apiKey: "YOUR API KEY",
    // Configure HTTP bearer authorization: bearer_auth
    accessToken: "YOUR BEARER TOKEN",
  });
  const api = new CrateApiAnalyticsApi(config);

  const body = {
    // number | Trailing window in days (1-365, default 30) (optional)
    days: 789,
  } satisfies AnalyticsDeliveryHealthRequest;

  try {
    const data = await api.analyticsDeliveryHealth(body);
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
| **days** | `number` | Trailing window in days (1-365, default 30) | [Optional] [Defaults to `undefined`] |

### Return type

[**DeliveryHealthReport**](DeliveryHealthReport.md)

### Authorization

[ApiKeyHeader](../README.md#ApiKeyHeader), [bearer_auth](../README.md#bearer_auth)

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Delivery-health report |  -  |
| **401** | Unauthorized |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## analyticsExportAlertFatigueCsv

> analyticsExportAlertFatigueCsv(days)



### Example

```ts
import {
  Configuration,
  CrateApiAnalyticsApi,
} from '@pulsegrid/sdk';
import type { AnalyticsExportAlertFatigueCsvRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: ApiKeyHeader
    apiKey: "YOUR API KEY",
    // Configure HTTP bearer authorization: bearer_auth
    accessToken: "YOUR BEARER TOKEN",
  });
  const api = new CrateApiAnalyticsApi(config);

  const body = {
    // number | Trailing window in days (1-365, default 30) (optional)
    days: 789,
  } satisfies AnalyticsExportAlertFatigueCsvRequest;

  try {
    const data = await api.analyticsExportAlertFatigueCsv(body);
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
| **days** | `number` | Trailing window in days (1-365, default 30) | [Optional] [Defaults to `undefined`] |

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
| **200** | Alert-fatigue CSV export |  -  |
| **401** | Unauthorized |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## analyticsExportDeliveryHealthCsv

> analyticsExportDeliveryHealthCsv(days)



### Example

```ts
import {
  Configuration,
  CrateApiAnalyticsApi,
} from '@pulsegrid/sdk';
import type { AnalyticsExportDeliveryHealthCsvRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: ApiKeyHeader
    apiKey: "YOUR API KEY",
    // Configure HTTP bearer authorization: bearer_auth
    accessToken: "YOUR BEARER TOKEN",
  });
  const api = new CrateApiAnalyticsApi(config);

  const body = {
    // number | Trailing window in days (1-365, default 30) (optional)
    days: 789,
  } satisfies AnalyticsExportDeliveryHealthCsvRequest;

  try {
    const data = await api.analyticsExportDeliveryHealthCsv(body);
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
| **days** | `number` | Trailing window in days (1-365, default 30) | [Optional] [Defaults to `undefined`] |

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
| **200** | Delivery-health CSV export |  -  |
| **401** | Unauthorized |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)

