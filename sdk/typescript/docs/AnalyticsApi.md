# AnalyticsApi

All URIs are relative to *http://localhost*

| Method | HTTP request | Description |
|------------- | ------------- | -------------|
| [**alertFatigueApiV1AnalyticsAlertFatigueGet**](AnalyticsApi.md#alertfatigueapiv1analyticsalertfatigueget) | **GET** /api/v1/analytics/alert-fatigue | Alert Fatigue |
| [**deadLetterDeliveriesApiV1AnalyticsDeliveriesDeadLetterGet**](AnalyticsApi.md#deadletterdeliveriesapiv1analyticsdeliveriesdeadletterget) | **GET** /api/v1/analytics/deliveries/dead-letter | Dead Letter Deliveries |
| [**deliveryHealthApiV1AnalyticsDeliveryHealthGet**](AnalyticsApi.md#deliveryhealthapiv1analyticsdeliveryhealthget) | **GET** /api/v1/analytics/delivery-health | Delivery Health |
| [**exportAlertFatigueCsvApiV1AnalyticsAlertFatigueExportCsvGet**](AnalyticsApi.md#exportalertfatiguecsvapiv1analyticsalertfatigueexportcsvget) | **GET** /api/v1/analytics/alert-fatigue/export.csv | Export Alert Fatigue Csv |
| [**exportDeliveryHealthCsvApiV1AnalyticsDeliveryHealthExportCsvGet**](AnalyticsApi.md#exportdeliveryhealthcsvapiv1analyticsdeliveryhealthexportcsvget) | **GET** /api/v1/analytics/delivery-health/export.csv | Export Delivery Health Csv |



## alertFatigueApiV1AnalyticsAlertFatigueGet

> AlertFatigueReport alertFatigueApiV1AnalyticsAlertFatigueGet(days)

Alert Fatigue

### Example

```ts
import {
  Configuration,
  AnalyticsApi,
} from '@pulsegrid/sdk';
import type { AlertFatigueApiV1AnalyticsAlertFatigueGetRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new AnalyticsApi(config);

  const body = {
    // number (optional)
    days: 56,
  } satisfies AlertFatigueApiV1AnalyticsAlertFatigueGetRequest;

  try {
    const data = await api.alertFatigueApiV1AnalyticsAlertFatigueGet(body);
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
| **days** | `number` |  | [Optional] [Defaults to `30`] |

### Return type

[**AlertFatigueReport**](AlertFatigueReport.md)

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


## deadLetterDeliveriesApiV1AnalyticsDeliveriesDeadLetterGet

> Array&lt;DeadLetterItem&gt; deadLetterDeliveriesApiV1AnalyticsDeliveriesDeadLetterGet(limit)

Dead Letter Deliveries

Unified dead-letter queue, newest first (V14.4).  Latest terminal attempt per logical webhook/notification delivery plus failed subscriber-webhook rows, each tagged with &#x60;&#x60;source&#x60;&#x60; and the ids the V14.1/V14.2 replay endpoints need.

### Example

```ts
import {
  Configuration,
  AnalyticsApi,
} from '@pulsegrid/sdk';
import type { DeadLetterDeliveriesApiV1AnalyticsDeliveriesDeadLetterGetRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new AnalyticsApi(config);

  const body = {
    // number (optional)
    limit: 56,
  } satisfies DeadLetterDeliveriesApiV1AnalyticsDeliveriesDeadLetterGetRequest;

  try {
    const data = await api.deadLetterDeliveriesApiV1AnalyticsDeliveriesDeadLetterGet(body);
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
| **limit** | `number` |  | [Optional] [Defaults to `50`] |

### Return type

[**Array&lt;DeadLetterItem&gt;**](DeadLetterItem.md)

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


## deliveryHealthApiV1AnalyticsDeliveryHealthGet

> DeliveryHealthReport deliveryHealthApiV1AnalyticsDeliveryHealthGet(days)

Delivery Health

Logical-delivery health per target over the trailing window (V14.4).  Readable by any member; see &#x60;&#x60;DeliveryHealthReport&#x60;&#x60; for the counting rule.

### Example

```ts
import {
  Configuration,
  AnalyticsApi,
} from '@pulsegrid/sdk';
import type { DeliveryHealthApiV1AnalyticsDeliveryHealthGetRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new AnalyticsApi(config);

  const body = {
    // number (optional)
    days: 56,
  } satisfies DeliveryHealthApiV1AnalyticsDeliveryHealthGetRequest;

  try {
    const data = await api.deliveryHealthApiV1AnalyticsDeliveryHealthGet(body);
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
| **days** | `number` |  | [Optional] [Defaults to `30`] |

### Return type

[**DeliveryHealthReport**](DeliveryHealthReport.md)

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


## exportAlertFatigueCsvApiV1AnalyticsAlertFatigueExportCsvGet

> any exportAlertFatigueCsvApiV1AnalyticsAlertFatigueExportCsvGet(days)

Export Alert Fatigue Csv

### Example

```ts
import {
  Configuration,
  AnalyticsApi,
} from '@pulsegrid/sdk';
import type { ExportAlertFatigueCsvApiV1AnalyticsAlertFatigueExportCsvGetRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new AnalyticsApi(config);

  const body = {
    // number (optional)
    days: 56,
  } satisfies ExportAlertFatigueCsvApiV1AnalyticsAlertFatigueExportCsvGetRequest;

  try {
    const data = await api.exportAlertFatigueCsvApiV1AnalyticsAlertFatigueExportCsvGet(body);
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
| **days** | `number` |  | [Optional] [Defaults to `30`] |

### Return type

**any**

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


## exportDeliveryHealthCsvApiV1AnalyticsDeliveryHealthExportCsvGet

> any exportDeliveryHealthCsvApiV1AnalyticsDeliveryHealthExportCsvGet(days)

Export Delivery Health Csv

The same delivery-health data as a downloadable flat CSV.

### Example

```ts
import {
  Configuration,
  AnalyticsApi,
} from '@pulsegrid/sdk';
import type { ExportDeliveryHealthCsvApiV1AnalyticsDeliveryHealthExportCsvGetRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new AnalyticsApi(config);

  const body = {
    // number (optional)
    days: 56,
  } satisfies ExportDeliveryHealthCsvApiV1AnalyticsDeliveryHealthExportCsvGetRequest;

  try {
    const data = await api.exportDeliveryHealthCsvApiV1AnalyticsDeliveryHealthExportCsvGet(body);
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
| **days** | `number` |  | [Optional] [Defaults to `30`] |

### Return type

**any**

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

