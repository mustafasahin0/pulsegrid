# CrateApiAnomaliesApi

All URIs are relative to *http://localhost*

| Method | HTTP request | Description |
|------------- | ------------- | -------------|
| [**acknowledgeAnomalyEvent**](CrateApiAnomaliesApi.md#acknowledgeanomalyevent) | **POST** /api/v1/anomalies/events/{event_id}/ack |  |
| [**createAnomalyRule**](CrateApiAnomaliesApi.md#createanomalyrule) | **POST** /api/v1/anomalies/rules |  |
| [**deleteAnomalyRule**](CrateApiAnomaliesApi.md#deleteanomalyrule) | **DELETE** /api/v1/anomalies/rules/{rule_id} |  |
| [**evaluateMonitor**](CrateApiAnomaliesApi.md#evaluatemonitor) | **POST** /api/v1/anomalies/evaluate/{monitor_id} |  |
| [**getAnomalyRule**](CrateApiAnomaliesApi.md#getanomalyrule) | **GET** /api/v1/anomalies/rules/{rule_id} |  |
| [**listAnomalyEvents**](CrateApiAnomaliesApi.md#listanomalyevents) | **GET** /api/v1/anomalies/events |  |
| [**listAnomalyRules**](CrateApiAnomaliesApi.md#listanomalyrules) | **GET** /api/v1/anomalies/rules |  |
| [**listAnomalySuppressionProposals**](CrateApiAnomaliesApi.md#listanomalysuppressionproposals) | **GET** /api/v1/anomalies/suppression-proposals |  |
| [**patchAnomalyRule**](CrateApiAnomaliesApi.md#patchanomalyrule) | **PATCH** /api/v1/anomalies/rules/{rule_id} |  |



## acknowledgeAnomalyEvent

> acknowledgeAnomalyEvent(eventId)



### Example

```ts
import {
  Configuration,
  CrateApiAnomaliesApi,
} from '@pulsegrid/sdk';
import type { AcknowledgeAnomalyEventRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: ApiKeyHeader
    apiKey: "YOUR API KEY",
    // Configure HTTP bearer authorization: bearer_auth
    accessToken: "YOUR BEARER TOKEN",
  });
  const api = new CrateApiAnomaliesApi(config);

  const body = {
    // number
    eventId: 56,
  } satisfies AcknowledgeAnomalyEventRequest;

  try {
    const data = await api.acknowledgeAnomalyEvent(body);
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
| **eventId** | `number` |  | [Defaults to `undefined`] |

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
| **200** | Acknowledge anomaly event |  -  |
| **401** | Unauthorized |  -  |
| **404** | Resource not found |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## createAnomalyRule

> createAnomalyRule(body)



### Example

```ts
import {
  Configuration,
  CrateApiAnomaliesApi,
} from '@pulsegrid/sdk';
import type { CreateAnomalyRuleRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: ApiKeyHeader
    apiKey: "YOUR API KEY",
    // Configure HTTP bearer authorization: bearer_auth
    accessToken: "YOUR BEARER TOKEN",
  });
  const api = new CrateApiAnomaliesApi(config);

  const body = {
    // any | Create anomaly rule request
    body: ...,
  } satisfies CreateAnomalyRuleRequest;

  try {
    const data = await api.createAnomalyRule(body);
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
| **body** | `any` | Create anomaly rule request | |

### Return type

`void` (Empty response body)

### Authorization

[ApiKeyHeader](../README.md#ApiKeyHeader), [bearer_auth](../README.md#bearer_auth)

### HTTP request headers

- **Content-Type**: `application/json`
- **Accept**: Not defined


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Create anomaly rule |  -  |
| **401** | Unauthorized |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## deleteAnomalyRule

> deleteAnomalyRule(ruleId)



### Example

```ts
import {
  Configuration,
  CrateApiAnomaliesApi,
} from '@pulsegrid/sdk';
import type { DeleteAnomalyRuleRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: ApiKeyHeader
    apiKey: "YOUR API KEY",
    // Configure HTTP bearer authorization: bearer_auth
    accessToken: "YOUR BEARER TOKEN",
  });
  const api = new CrateApiAnomaliesApi(config);

  const body = {
    // number
    ruleId: 56,
  } satisfies DeleteAnomalyRuleRequest;

  try {
    const data = await api.deleteAnomalyRule(body);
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
| **ruleId** | `number` |  | [Defaults to `undefined`] |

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
| **204** | Delete anomaly rule |  -  |
| **401** | Unauthorized |  -  |
| **404** | Resource not found |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## evaluateMonitor

> evaluateMonitor(monitorId, body)



### Example

```ts
import {
  Configuration,
  CrateApiAnomaliesApi,
} from '@pulsegrid/sdk';
import type { EvaluateMonitorRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: ApiKeyHeader
    apiKey: "YOUR API KEY",
    // Configure HTTP bearer authorization: bearer_auth
    accessToken: "YOUR BEARER TOKEN",
  });
  const api = new CrateApiAnomaliesApi(config);

  const body = {
    // number
    monitorId: 56,
    // any | Evaluate monitor request
    body: ...,
  } satisfies EvaluateMonitorRequest;

  try {
    const data = await api.evaluateMonitor(body);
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
| **monitorId** | `number` |  | [Defaults to `undefined`] |
| **body** | `any` | Evaluate monitor request | |

### Return type

`void` (Empty response body)

### Authorization

[ApiKeyHeader](../README.md#ApiKeyHeader), [bearer_auth](../README.md#bearer_auth)

### HTTP request headers

- **Content-Type**: `application/json`
- **Accept**: Not defined


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Evaluate monitor |  -  |
| **401** | Unauthorized |  -  |
| **404** | Resource not found |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## getAnomalyRule

> any getAnomalyRule(ruleId)



### Example

```ts
import {
  Configuration,
  CrateApiAnomaliesApi,
} from '@pulsegrid/sdk';
import type { GetAnomalyRuleRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: ApiKeyHeader
    apiKey: "YOUR API KEY",
    // Configure HTTP bearer authorization: bearer_auth
    accessToken: "YOUR BEARER TOKEN",
  });
  const api = new CrateApiAnomaliesApi(config);

  const body = {
    // number
    ruleId: 56,
  } satisfies GetAnomalyRuleRequest;

  try {
    const data = await api.getAnomalyRule(body);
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
| **ruleId** | `number` |  | [Defaults to `undefined`] |

### Return type

**any**

### Authorization

[ApiKeyHeader](../README.md#ApiKeyHeader), [bearer_auth](../README.md#bearer_auth)

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Get anomaly rule |  -  |
| **401** | Unauthorized |  -  |
| **404** | Resource not found |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## listAnomalyEvents

> any listAnomalyEvents()



### Example

```ts
import {
  Configuration,
  CrateApiAnomaliesApi,
} from '@pulsegrid/sdk';
import type { ListAnomalyEventsRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: ApiKeyHeader
    apiKey: "YOUR API KEY",
    // Configure HTTP bearer authorization: bearer_auth
    accessToken: "YOUR BEARER TOKEN",
  });
  const api = new CrateApiAnomaliesApi(config);

  try {
    const data = await api.listAnomalyEvents();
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

**any**

### Authorization

[ApiKeyHeader](../README.md#ApiKeyHeader), [bearer_auth](../README.md#bearer_auth)

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | List anomaly events |  -  |
| **401** | Unauthorized |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## listAnomalyRules

> any listAnomalyRules()



### Example

```ts
import {
  Configuration,
  CrateApiAnomaliesApi,
} from '@pulsegrid/sdk';
import type { ListAnomalyRulesRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: ApiKeyHeader
    apiKey: "YOUR API KEY",
    // Configure HTTP bearer authorization: bearer_auth
    accessToken: "YOUR BEARER TOKEN",
  });
  const api = new CrateApiAnomaliesApi(config);

  try {
    const data = await api.listAnomalyRules();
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

**any**

### Authorization

[ApiKeyHeader](../README.md#ApiKeyHeader), [bearer_auth](../README.md#bearer_auth)

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | List anomaly rules |  -  |
| **401** | Unauthorized |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## listAnomalySuppressionProposals

> any listAnomalySuppressionProposals()



### Example

```ts
import {
  Configuration,
  CrateApiAnomaliesApi,
} from '@pulsegrid/sdk';
import type { ListAnomalySuppressionProposalsRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: ApiKeyHeader
    apiKey: "YOUR API KEY",
    // Configure HTTP bearer authorization: bearer_auth
    accessToken: "YOUR BEARER TOKEN",
  });
  const api = new CrateApiAnomaliesApi(config);

  try {
    const data = await api.listAnomalySuppressionProposals();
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

**any**

### Authorization

[ApiKeyHeader](../README.md#ApiKeyHeader), [bearer_auth](../README.md#bearer_auth)

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | List anomaly suppression proposals |  -  |
| **401** | Unauthorized |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


## patchAnomalyRule

> patchAnomalyRule(ruleId, body)



### Example

```ts
import {
  Configuration,
  CrateApiAnomaliesApi,
} from '@pulsegrid/sdk';
import type { PatchAnomalyRuleRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: ApiKeyHeader
    apiKey: "YOUR API KEY",
    // Configure HTTP bearer authorization: bearer_auth
    accessToken: "YOUR BEARER TOKEN",
  });
  const api = new CrateApiAnomaliesApi(config);

  const body = {
    // number
    ruleId: 56,
    // any | Patch anomaly rule request
    body: ...,
  } satisfies PatchAnomalyRuleRequest;

  try {
    const data = await api.patchAnomalyRule(body);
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
| **ruleId** | `number` |  | [Defaults to `undefined`] |
| **body** | `any` | Patch anomaly rule request | |

### Return type

`void` (Empty response body)

### Authorization

[ApiKeyHeader](../README.md#ApiKeyHeader), [bearer_auth](../README.md#bearer_auth)

### HTTP request headers

- **Content-Type**: `application/json`
- **Accept**: Not defined


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Patch anomaly rule |  -  |
| **401** | Unauthorized |  -  |
| **404** | Resource not found |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)

