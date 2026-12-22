# AnomaliesApi

All URIs are relative to *http://localhost*

| Method | HTTP request | Description |
|------------- | ------------- | -------------|
| [**acknowledgeAnomalyEventApiV1AnomaliesEventsEventIdAckPost**](AnomaliesApi.md#acknowledgeanomalyeventapiv1anomalieseventseventidackpost) | **POST** /api/v1/anomalies/events/{event_id}/ack | Acknowledge Anomaly Event |
| [**createAnomalyRuleApiV1AnomaliesRulesPost**](AnomaliesApi.md#createanomalyruleapiv1anomaliesrulespost) | **POST** /api/v1/anomalies/rules | Create Anomaly Rule |
| [**deleteAnomalyRuleApiV1AnomaliesRulesRuleIdDelete**](AnomaliesApi.md#deleteanomalyruleapiv1anomaliesrulesruleiddelete) | **DELETE** /api/v1/anomalies/rules/{rule_id} | Delete Anomaly Rule |
| [**evaluateMonitorApiV1AnomaliesEvaluateMonitorIdPost**](AnomaliesApi.md#evaluatemonitorapiv1anomaliesevaluatemonitoridpost) | **POST** /api/v1/anomalies/evaluate/{monitor_id} | Evaluate Monitor |
| [**getAnomalyRuleApiV1AnomaliesRulesRuleIdGet**](AnomaliesApi.md#getanomalyruleapiv1anomaliesrulesruleidget) | **GET** /api/v1/anomalies/rules/{rule_id} | Get Anomaly Rule |
| [**listAnomalyEventsApiV1AnomaliesEventsGet**](AnomaliesApi.md#listanomalyeventsapiv1anomalieseventsget) | **GET** /api/v1/anomalies/events | List Anomaly Events |
| [**listAnomalyRulesApiV1AnomaliesRulesGet**](AnomaliesApi.md#listanomalyrulesapiv1anomaliesrulesget) | **GET** /api/v1/anomalies/rules | List Anomaly Rules |
| [**patchAnomalyRuleApiV1AnomaliesRulesRuleIdPatch**](AnomaliesApi.md#patchanomalyruleapiv1anomaliesrulesruleidpatch) | **PATCH** /api/v1/anomalies/rules/{rule_id} | Patch Anomaly Rule |



## acknowledgeAnomalyEventApiV1AnomaliesEventsEventIdAckPost

> AnomalyEventRead acknowledgeAnomalyEventApiV1AnomaliesEventsEventIdAckPost(eventId)

Acknowledge Anomaly Event

### Example

```ts
import {
  Configuration,
  AnomaliesApi,
} from '@pulsegrid/sdk';
import type { AcknowledgeAnomalyEventApiV1AnomaliesEventsEventIdAckPostRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new AnomaliesApi(config);

  const body = {
    // number
    eventId: 56,
  } satisfies AcknowledgeAnomalyEventApiV1AnomaliesEventsEventIdAckPostRequest;

  try {
    const data = await api.acknowledgeAnomalyEventApiV1AnomaliesEventsEventIdAckPost(body);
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

[**AnomalyEventRead**](AnomalyEventRead.md)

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


## createAnomalyRuleApiV1AnomaliesRulesPost

> AnomalyRuleRead createAnomalyRuleApiV1AnomaliesRulesPost(anomalyRuleCreateRequest)

Create Anomaly Rule

### Example

```ts
import {
  Configuration,
  AnomaliesApi,
} from '@pulsegrid/sdk';
import type { CreateAnomalyRuleApiV1AnomaliesRulesPostRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new AnomaliesApi(config);

  const body = {
    // AnomalyRuleCreateRequest
    anomalyRuleCreateRequest: ...,
  } satisfies CreateAnomalyRuleApiV1AnomaliesRulesPostRequest;

  try {
    const data = await api.createAnomalyRuleApiV1AnomaliesRulesPost(body);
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
| **anomalyRuleCreateRequest** | [AnomalyRuleCreateRequest](AnomalyRuleCreateRequest.md) |  | |

### Return type

[**AnomalyRuleRead**](AnomalyRuleRead.md)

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


## deleteAnomalyRuleApiV1AnomaliesRulesRuleIdDelete

> deleteAnomalyRuleApiV1AnomaliesRulesRuleIdDelete(ruleId)

Delete Anomaly Rule

### Example

```ts
import {
  Configuration,
  AnomaliesApi,
} from '@pulsegrid/sdk';
import type { DeleteAnomalyRuleApiV1AnomaliesRulesRuleIdDeleteRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new AnomaliesApi(config);

  const body = {
    // number
    ruleId: 56,
  } satisfies DeleteAnomalyRuleApiV1AnomaliesRulesRuleIdDeleteRequest;

  try {
    const data = await api.deleteAnomalyRuleApiV1AnomaliesRulesRuleIdDelete(body);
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


## evaluateMonitorApiV1AnomaliesEvaluateMonitorIdPost

> AnomalyEvaluateResponse evaluateMonitorApiV1AnomaliesEvaluateMonitorIdPost(monitorId, anomalyEvaluateRequest)

Evaluate Monitor

Evaluate the monitor\&#39;s active anomaly rules (or one explicit rule) against the observed value and raise events for threshold breaches.

### Example

```ts
import {
  Configuration,
  AnomaliesApi,
} from '@pulsegrid/sdk';
import type { EvaluateMonitorApiV1AnomaliesEvaluateMonitorIdPostRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new AnomaliesApi(config);

  const body = {
    // number
    monitorId: 56,
    // AnomalyEvaluateRequest (optional)
    anomalyEvaluateRequest: ...,
  } satisfies EvaluateMonitorApiV1AnomaliesEvaluateMonitorIdPostRequest;

  try {
    const data = await api.evaluateMonitorApiV1AnomaliesEvaluateMonitorIdPost(body);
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
| **anomalyEvaluateRequest** | [AnomalyEvaluateRequest](AnomalyEvaluateRequest.md) |  | [Optional] |

### Return type

[**AnomalyEvaluateResponse**](AnomalyEvaluateResponse.md)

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


## getAnomalyRuleApiV1AnomaliesRulesRuleIdGet

> AnomalyRuleRead getAnomalyRuleApiV1AnomaliesRulesRuleIdGet(ruleId)

Get Anomaly Rule

### Example

```ts
import {
  Configuration,
  AnomaliesApi,
} from '@pulsegrid/sdk';
import type { GetAnomalyRuleApiV1AnomaliesRulesRuleIdGetRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new AnomaliesApi(config);

  const body = {
    // number
    ruleId: 56,
  } satisfies GetAnomalyRuleApiV1AnomaliesRulesRuleIdGetRequest;

  try {
    const data = await api.getAnomalyRuleApiV1AnomaliesRulesRuleIdGet(body);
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

[**AnomalyRuleRead**](AnomalyRuleRead.md)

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


## listAnomalyEventsApiV1AnomaliesEventsGet

> AnomalyEventListResponse listAnomalyEventsApiV1AnomaliesEventsGet(status, monitorId, limit, offset)

List Anomaly Events

Recent anomaly events for the org, newest first, with the true total.  Issue #235: &#x60;&#x60;limit&#x60;&#x60; / &#x60;&#x60;offset&#x60;&#x60; bound the page. &#x60;&#x60;AnomalyEvent&#x60;&#x60; rows are append-only (every rule trip inserts a row) and nothing in &#x60;&#x60;backend/app&#x60;&#x60; prunes them, so an unbounded list made one GET cost the org\&#39;s entire anomaly history on each anomalies dashboard page load. The bounds mirror &#x60;&#x60;GET /audit-logs&#x60;&#x60; and #217/#208\&#39;s paged lists: same parameter names, same default 50 and maximum 200, and the same &#x60;&#x60;detected_at&#x60;&#x60; desc + &#x60;&#x60;id&#x60;&#x60; desc ordering that &#x60;&#x60;offset&#x60;&#x60; pages through.  The default is 50 (not the tighter 20 used by &#x60;&#x60;list_workflow_runs&#x60;&#x60;) to match the established paged-list convention. Issue #363 reverses #235\&#39;s bare-list response shape — the same reversal #364 made for config snapshots in #350 — because the anomalies dashboard derives its open-events badge from the loaded page: any unacknowledged event older than the newest 50 rows vanished from the badge count and the badge showed a false all-clear. The envelope (&#x60;&#x60;items&#x60;&#x60; / &#x60;&#x60;total&#x60;&#x60; / &#x60;&#x60;limit&#x60;&#x60; / &#x60;&#x60;offset&#x60;&#x60;, mirroring &#x60;&#x60;AuditLogListResponse&#x60;&#x60;) lets the client report the org\&#39;s true open count and page past the first page; the bounding itself is unchanged.

### Example

```ts
import {
  Configuration,
  AnomaliesApi,
} from '@pulsegrid/sdk';
import type { ListAnomalyEventsApiV1AnomaliesEventsGetRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new AnomaliesApi(config);

  const body = {
    // 'open' | 'acknowledged' (optional)
    status: status_example,
    // number (optional)
    monitorId: 56,
    // number (optional)
    limit: 56,
    // number (optional)
    offset: 56,
  } satisfies ListAnomalyEventsApiV1AnomaliesEventsGetRequest;

  try {
    const data = await api.listAnomalyEventsApiV1AnomaliesEventsGet(body);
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
| **status** | `open`, `acknowledged` |  | [Optional] [Defaults to `undefined`] [Enum: open, acknowledged] |
| **monitorId** | `number` |  | [Optional] [Defaults to `undefined`] |
| **limit** | `number` |  | [Optional] [Defaults to `50`] |
| **offset** | `number` |  | [Optional] [Defaults to `0`] |

### Return type

[**AnomalyEventListResponse**](AnomalyEventListResponse.md)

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


## listAnomalyRulesApiV1AnomaliesRulesGet

> Array&lt;AnomalyRuleRead&gt; listAnomalyRulesApiV1AnomaliesRulesGet()

List Anomaly Rules

### Example

```ts
import {
  Configuration,
  AnomaliesApi,
} from '@pulsegrid/sdk';
import type { ListAnomalyRulesApiV1AnomaliesRulesGetRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new AnomaliesApi(config);

  try {
    const data = await api.listAnomalyRulesApiV1AnomaliesRulesGet();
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

[**Array&lt;AnomalyRuleRead&gt;**](AnomalyRuleRead.md)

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


## patchAnomalyRuleApiV1AnomaliesRulesRuleIdPatch

> AnomalyRuleRead patchAnomalyRuleApiV1AnomaliesRulesRuleIdPatch(ruleId, anomalyRulePatchRequest)

Patch Anomaly Rule

### Example

```ts
import {
  Configuration,
  AnomaliesApi,
} from '@pulsegrid/sdk';
import type { PatchAnomalyRuleApiV1AnomaliesRulesRuleIdPatchRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new AnomaliesApi(config);

  const body = {
    // number
    ruleId: 56,
    // AnomalyRulePatchRequest
    anomalyRulePatchRequest: ...,
  } satisfies PatchAnomalyRuleApiV1AnomaliesRulesRuleIdPatchRequest;

  try {
    const data = await api.patchAnomalyRuleApiV1AnomaliesRulesRuleIdPatch(body);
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
| **anomalyRulePatchRequest** | [AnomalyRulePatchRequest](AnomalyRulePatchRequest.md) |  | |

### Return type

[**AnomalyRuleRead**](AnomalyRuleRead.md)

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

