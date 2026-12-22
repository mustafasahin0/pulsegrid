# MonitorsApi

All URIs are relative to *http://localhost*

| Method | HTTP request | Description |
|------------- | ------------- | -------------|
| [**bulkMonitorsApiV1MonitorsBulkPost**](MonitorsApi.md#bulkmonitorsapiv1monitorsbulkpost) | **POST** /api/v1/monitors/bulk | Bulk Monitors |
| [**checkNowApiV1MonitorsMonitorIdCheckNowPost**](MonitorsApi.md#checknowapiv1monitorsmonitoridchecknowpost) | **POST** /api/v1/monitors/{monitor_id}/check-now | Check Now |
| [**createMonitorApiV1MonitorsPost**](MonitorsApi.md#createmonitorapiv1monitorspost) | **POST** /api/v1/monitors | Create Monitor |
| [**deleteMonitorApiV1MonitorsMonitorIdDelete**](MonitorsApi.md#deletemonitorapiv1monitorsmonitoriddelete) | **DELETE** /api/v1/monitors/{monitor_id} | Delete Monitor |
| [**diffRevisionsApiV1MonitorsMonitorIdRevisionsDiffGet**](MonitorsApi.md#diffrevisionsapiv1monitorsmonitoridrevisionsdiffget) | **GET** /api/v1/monitors/{monitor_id}/revisions/diff | Diff Revisions |
| [**getMonitorApiV1MonitorsMonitorIdGet**](MonitorsApi.md#getmonitorapiv1monitorsmonitoridget) | **GET** /api/v1/monitors/{monitor_id} | Get Monitor |
| [**getRevisionApiV1MonitorsMonitorIdRevisionsRevisionIdGet**](MonitorsApi.md#getrevisionapiv1monitorsmonitoridrevisionsrevisionidget) | **GET** /api/v1/monitors/{monitor_id}/revisions/{revision_id} | Get Revision |
| [**listMonitorsApiV1MonitorsGet**](MonitorsApi.md#listmonitorsapiv1monitorsget) | **GET** /api/v1/monitors | List Monitors |
| [**listRevisionsApiV1MonitorsMonitorIdRevisionsGet**](MonitorsApi.md#listrevisionsapiv1monitorsmonitoridrevisionsget) | **GET** /api/v1/monitors/{monitor_id}/revisions | List Revisions |
| [**monitorBrowserRunScreenshotApiV1MonitorsMonitorIdBrowserRunsRunIdScreenshotGet**](MonitorsApi.md#monitorbrowserrunscreenshotapiv1monitorsmonitoridbrowserrunsrunidscreenshotget) | **GET** /api/v1/monitors/{monitor_id}/browser-runs/{run_id}/screenshot | Monitor Browser Run Screenshot |
| [**monitorBrowserRunsApiV1MonitorsMonitorIdBrowserRunsGet**](MonitorsApi.md#monitorbrowserrunsapiv1monitorsmonitoridbrowserrunsget) | **GET** /api/v1/monitors/{monitor_id}/browser-runs | Monitor Browser Runs |
| [**monitorHistoryApiV1MonitorsMonitorIdHistoryGet**](MonitorsApi.md#monitorhistoryapiv1monitorsmonitoridhistoryget) | **GET** /api/v1/monitors/{monitor_id}/history | Monitor History |
| [**monitorMetricsApiV1MonitorsMonitorIdMetricsGet**](MonitorsApi.md#monitormetricsapiv1monitorsmonitoridmetricsget) | **GET** /api/v1/monitors/{monitor_id}/metrics | Monitor Metrics |
| [**monitorStatsApiV1MonitorsMonitorIdStatsGet**](MonitorsApi.md#monitorstatsapiv1monitorsmonitoridstatsget) | **GET** /api/v1/monitors/{monitor_id}/stats | Monitor Stats |
| [**restoreRevisionApiV1MonitorsMonitorIdRevisionsRevisionIdRestorePost**](MonitorsApi.md#restorerevisionapiv1monitorsmonitoridrevisionsrevisionidrestorepost) | **POST** /api/v1/monitors/{monitor_id}/revisions/{revision_id}/restore | Restore Revision |
| [**updateMonitorApiV1MonitorsMonitorIdPatch**](MonitorsApi.md#updatemonitorapiv1monitorsmonitoridpatch) | **PATCH** /api/v1/monitors/{monitor_id} | Update Monitor |



## bulkMonitorsApiV1MonitorsBulkPost

> MonitorBulkResult bulkMonitorsApiV1MonitorsBulkPost(monitorBulkRequest)

Bulk Monitors

V6.2: one action over many monitors — pause / resume / assign_group / add_tag / delete. Every id must belong to the org (404 otherwise; there is no partial application). The whole batch commits in one transaction and is recorded as a single &#x60;&#x60;monitor.bulk&#x60;&#x60; audit row.

### Example

```ts
import {
  Configuration,
  MonitorsApi,
} from '@pulsegrid/sdk';
import type { BulkMonitorsApiV1MonitorsBulkPostRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new MonitorsApi(config);

  const body = {
    // MonitorBulkRequest
    monitorBulkRequest: ...,
  } satisfies BulkMonitorsApiV1MonitorsBulkPostRequest;

  try {
    const data = await api.bulkMonitorsApiV1MonitorsBulkPost(body);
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
| **monitorBulkRequest** | [MonitorBulkRequest](MonitorBulkRequest.md) |  | |

### Return type

[**MonitorBulkResult**](MonitorBulkResult.md)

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


## checkNowApiV1MonitorsMonitorIdCheckNowPost

> CheckResultRead checkNowApiV1MonitorsMonitorIdCheckNowPost(monitorId)

Check Now

Run one synthetic check per region immediately and record the results.  V4.3: every per-region row is persisted (visible via /history); the response carries the aggregated worst-region outcome.  V16.4 fix: agent-assigned monitors are rejected (422) — check-now executes cloud-side, which would (a) duplicate the agent\&#39;s execution and (b) turn a save-time-SSRF-exempt private assigned target into a cloud-side fetch vector. Assigned monitors are checked by their agent; poll/post via /probe-agents/me/_* instead.

### Example

```ts
import {
  Configuration,
  MonitorsApi,
} from '@pulsegrid/sdk';
import type { CheckNowApiV1MonitorsMonitorIdCheckNowPostRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new MonitorsApi(config);

  const body = {
    // number
    monitorId: 56,
  } satisfies CheckNowApiV1MonitorsMonitorIdCheckNowPostRequest;

  try {
    const data = await api.checkNowApiV1MonitorsMonitorIdCheckNowPost(body);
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

### Return type

[**CheckResultRead**](CheckResultRead.md)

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


## createMonitorApiV1MonitorsPost

> MonitorRead createMonitorApiV1MonitorsPost(monitorCreateRequest)

Create Monitor

### Example

```ts
import {
  Configuration,
  MonitorsApi,
} from '@pulsegrid/sdk';
import type { CreateMonitorApiV1MonitorsPostRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new MonitorsApi(config);

  const body = {
    // MonitorCreateRequest
    monitorCreateRequest: ...,
  } satisfies CreateMonitorApiV1MonitorsPostRequest;

  try {
    const data = await api.createMonitorApiV1MonitorsPost(body);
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
| **monitorCreateRequest** | [MonitorCreateRequest](MonitorCreateRequest.md) |  | |

### Return type

[**MonitorRead**](MonitorRead.md)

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


## deleteMonitorApiV1MonitorsMonitorIdDelete

> deleteMonitorApiV1MonitorsMonitorIdDelete(monitorId)

Delete Monitor

### Example

```ts
import {
  Configuration,
  MonitorsApi,
} from '@pulsegrid/sdk';
import type { DeleteMonitorApiV1MonitorsMonitorIdDeleteRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new MonitorsApi(config);

  const body = {
    // number
    monitorId: 56,
  } satisfies DeleteMonitorApiV1MonitorsMonitorIdDeleteRequest;

  try {
    const data = await api.deleteMonitorApiV1MonitorsMonitorIdDelete(body);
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


## diffRevisionsApiV1MonitorsMonitorIdRevisionsDiffGet

> RevisionDiffResponse diffRevisionsApiV1MonitorsMonitorIdRevisionsDiffGet(monitorId, from, to)

Diff Revisions

Field-level diff between two revisions (&#x60;&#x60;?from&#x3D;&amp;to&#x3D;&#x60;&#x60; versions).  &#x60;&#x60;changes&#x60;&#x60; lists only the fields whose values differ, in &#x60;&#x60;MONITOR_CONFIG_FIELDS&#x60;&#x60; order; the direction is from → to, so swapping the two versions swaps the &#x60;&#x60;from_value&#x60;&#x60; / &#x60;&#x60;to_value&#x60;&#x60; columns. Identical versions (or identical configs) yield an empty &#x60;&#x60;changes&#x60;&#x60; list.  Issue #112: member-facing read — for everyone but a human writer role the credential field\&#39;s &#x60;&#x60;from_value&#x60;&#x60; / &#x60;&#x60;to_value&#x60;&#x60; are masked. The changed-field list itself stays truthful (a member may learn that headers changed, never to or from what), and change detection runs against the raw snapshots, so masking never alters which fields are reported.

### Example

```ts
import {
  Configuration,
  MonitorsApi,
} from '@pulsegrid/sdk';
import type { DiffRevisionsApiV1MonitorsMonitorIdRevisionsDiffGetRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new MonitorsApi(config);

  const body = {
    // number
    monitorId: 56,
    // number
    from: 56,
    // number
    to: 56,
  } satisfies DiffRevisionsApiV1MonitorsMonitorIdRevisionsDiffGetRequest;

  try {
    const data = await api.diffRevisionsApiV1MonitorsMonitorIdRevisionsDiffGet(body);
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
| **from** | `number` |  | [Defaults to `undefined`] |
| **to** | `number` |  | [Defaults to `undefined`] |

### Return type

[**RevisionDiffResponse**](RevisionDiffResponse.md)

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


## getMonitorApiV1MonitorsMonitorIdGet

> MonitorRead getMonitorApiV1MonitorsMonitorIdGet(monitorId)

Get Monitor

Member-facing read — header credentials masked for non-writers (#70).

### Example

```ts
import {
  Configuration,
  MonitorsApi,
} from '@pulsegrid/sdk';
import type { GetMonitorApiV1MonitorsMonitorIdGetRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new MonitorsApi(config);

  const body = {
    // number
    monitorId: 56,
  } satisfies GetMonitorApiV1MonitorsMonitorIdGetRequest;

  try {
    const data = await api.getMonitorApiV1MonitorsMonitorIdGet(body);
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

### Return type

[**MonitorRead**](MonitorRead.md)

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


## getRevisionApiV1MonitorsMonitorIdRevisionsRevisionIdGet

> MonitorRevisionRead getRevisionApiV1MonitorsMonitorIdRevisionsRevisionIdGet(monitorId, revisionId)

Get Revision

One revision, snapshot included.  Issue #112: member-facing read — snapshot header credentials are masked for everyone but a human writer role (see &#x60;&#x60;_revision_read&#x60;&#x60;).

### Example

```ts
import {
  Configuration,
  MonitorsApi,
} from '@pulsegrid/sdk';
import type { GetRevisionApiV1MonitorsMonitorIdRevisionsRevisionIdGetRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new MonitorsApi(config);

  const body = {
    // number
    monitorId: 56,
    // number
    revisionId: 56,
  } satisfies GetRevisionApiV1MonitorsMonitorIdRevisionsRevisionIdGetRequest;

  try {
    const data = await api.getRevisionApiV1MonitorsMonitorIdRevisionsRevisionIdGet(body);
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
| **revisionId** | `number` |  | [Defaults to `undefined`] |

### Return type

[**MonitorRevisionRead**](MonitorRevisionRead.md)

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


## listMonitorsApiV1MonitorsGet

> Array&lt;MonitorRead&gt; listMonitorsApiV1MonitorsGet(groupId, tag)

List Monitors

V6.2: optional &#x60;&#x60;group_id&#x60;&#x60; / &#x60;&#x60;tag&#x60;&#x60; filters.  &#x60;&#x60;group_id&#x60;&#x60; filters in SQL (indexed column); &#x60;&#x60;tag&#x60;&#x60; matches one tag exactly in Python — tags live in a JSON string column, and parsing per row keeps the match exact and dialect-independent.  Issue #70: member-facing read — custom-header credentials are masked for everyone but a human writer role that configures them.

### Example

```ts
import {
  Configuration,
  MonitorsApi,
} from '@pulsegrid/sdk';
import type { ListMonitorsApiV1MonitorsGetRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new MonitorsApi(config);

  const body = {
    // number (optional)
    groupId: 56,
    // string (optional)
    tag: tag_example,
  } satisfies ListMonitorsApiV1MonitorsGetRequest;

  try {
    const data = await api.listMonitorsApiV1MonitorsGet(body);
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
| **groupId** | `number` |  | [Optional] [Defaults to `undefined`] |
| **tag** | `string` |  | [Optional] [Defaults to `undefined`] |

### Return type

[**Array&lt;MonitorRead&gt;**](MonitorRead.md)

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


## listRevisionsApiV1MonitorsMonitorIdRevisionsGet

> Array&lt;MonitorRevisionRead&gt; listRevisionsApiV1MonitorsMonitorIdRevisionsGet(monitorId, limit)

List Revisions

Revision history for one monitor, newest first.  &#x60;&#x60;limit&#x60;&#x60; caps the page — revisions accumulate one row per effective update, so long-lived monitors can have many.  Issue #112: member-facing read — snapshot header credentials are masked for everyone but a human writer role (a write-scoped key\&#39;s synthetic admin membership is masked too).

### Example

```ts
import {
  Configuration,
  MonitorsApi,
} from '@pulsegrid/sdk';
import type { ListRevisionsApiV1MonitorsMonitorIdRevisionsGetRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new MonitorsApi(config);

  const body = {
    // number
    monitorId: 56,
    // number (optional)
    limit: 56,
  } satisfies ListRevisionsApiV1MonitorsMonitorIdRevisionsGetRequest;

  try {
    const data = await api.listRevisionsApiV1MonitorsMonitorIdRevisionsGet(body);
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
| **limit** | `number` |  | [Optional] [Defaults to `100`] |

### Return type

[**Array&lt;MonitorRevisionRead&gt;**](MonitorRevisionRead.md)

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


## monitorBrowserRunScreenshotApiV1MonitorsMonitorIdBrowserRunsRunIdScreenshotGet

> any monitorBrowserRunScreenshotApiV1MonitorsMonitorIdBrowserRunsRunIdScreenshotGet(monitorId, runId)

Monitor Browser Run Screenshot

V18: failure screenshot for a browser run (writers only).  Screenshots are secret-bearing (page content may show filled credentials), so API-key principals are rejected even when they hold a writer role, and the response is &#x60;&#x60;private, no-store&#x60;&#x60;.

### Example

```ts
import {
  Configuration,
  MonitorsApi,
} from '@pulsegrid/sdk';
import type { MonitorBrowserRunScreenshotApiV1MonitorsMonitorIdBrowserRunsRunIdScreenshotGetRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new MonitorsApi(config);

  const body = {
    // number
    monitorId: 56,
    // number
    runId: 56,
  } satisfies MonitorBrowserRunScreenshotApiV1MonitorsMonitorIdBrowserRunsRunIdScreenshotGetRequest;

  try {
    const data = await api.monitorBrowserRunScreenshotApiV1MonitorsMonitorIdBrowserRunsRunIdScreenshotGet(body);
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
| **runId** | `number` |  | [Defaults to `undefined`] |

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


## monitorBrowserRunsApiV1MonitorsMonitorIdBrowserRunsGet

> Array&lt;BrowserRunRead&gt; monitorBrowserRunsApiV1MonitorsMonitorIdBrowserRunsGet(monitorId, limit)

Monitor Browser Runs

V18: recent browser runs for a monitor (readable by any member).  Step results never carry fill values, and the screenshot blob is deliberately not serialized here — fetch it through the gated screenshot endpoint instead.

### Example

```ts
import {
  Configuration,
  MonitorsApi,
} from '@pulsegrid/sdk';
import type { MonitorBrowserRunsApiV1MonitorsMonitorIdBrowserRunsGetRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new MonitorsApi(config);

  const body = {
    // number
    monitorId: 56,
    // number (optional)
    limit: 56,
  } satisfies MonitorBrowserRunsApiV1MonitorsMonitorIdBrowserRunsGetRequest;

  try {
    const data = await api.monitorBrowserRunsApiV1MonitorsMonitorIdBrowserRunsGet(body);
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
| **limit** | `number` |  | [Optional] [Defaults to `50`] |

### Return type

[**Array&lt;BrowserRunRead&gt;**](BrowserRunRead.md)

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


## monitorHistoryApiV1MonitorsMonitorIdHistoryGet

> Array&lt;CheckResultRead&gt; monitorHistoryApiV1MonitorsMonitorIdHistoryGet(monitorId, limit)

Monitor History

### Example

```ts
import {
  Configuration,
  MonitorsApi,
} from '@pulsegrid/sdk';
import type { MonitorHistoryApiV1MonitorsMonitorIdHistoryGetRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new MonitorsApi(config);

  const body = {
    // number
    monitorId: 56,
    // number (optional)
    limit: 56,
  } satisfies MonitorHistoryApiV1MonitorsMonitorIdHistoryGetRequest;

  try {
    const data = await api.monitorHistoryApiV1MonitorsMonitorIdHistoryGet(body);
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
| **limit** | `number` |  | [Optional] [Defaults to `100`] |

### Return type

[**Array&lt;CheckResultRead&gt;**](CheckResultRead.md)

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


## monitorMetricsApiV1MonitorsMonitorIdMetricsGet

> MonitorMetrics monitorMetricsApiV1MonitorsMonitorIdMetricsGet(monitorId, days)

Monitor Metrics

V4.3: p50/p95/p99 latency &amp; uptime over the last N days.  Reported overall (all regions pooled) and per probe region.

### Example

```ts
import {
  Configuration,
  MonitorsApi,
} from '@pulsegrid/sdk';
import type { MonitorMetricsApiV1MonitorsMonitorIdMetricsGetRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new MonitorsApi(config);

  const body = {
    // number
    monitorId: 56,
    // number (optional)
    days: 56,
  } satisfies MonitorMetricsApiV1MonitorsMonitorIdMetricsGetRequest;

  try {
    const data = await api.monitorMetricsApiV1MonitorsMonitorIdMetricsGet(body);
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
| **days** | `number` |  | [Optional] [Defaults to `7`] |

### Return type

[**MonitorMetrics**](MonitorMetrics.md)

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


## monitorStatsApiV1MonitorsMonitorIdStatsGet

> MonitorStats monitorStatsApiV1MonitorsMonitorIdStatsGet(monitorId)

Monitor Stats

### Example

```ts
import {
  Configuration,
  MonitorsApi,
} from '@pulsegrid/sdk';
import type { MonitorStatsApiV1MonitorsMonitorIdStatsGetRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new MonitorsApi(config);

  const body = {
    // number
    monitorId: 56,
  } satisfies MonitorStatsApiV1MonitorsMonitorIdStatsGetRequest;

  try {
    const data = await api.monitorStatsApiV1MonitorsMonitorIdStatsGet(body);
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

### Return type

[**MonitorStats**](MonitorStats.md)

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


## restoreRevisionApiV1MonitorsMonitorIdRevisionsRevisionIdRestorePost

> MonitorRead restoreRevisionApiV1MonitorsMonitorIdRevisionsRevisionIdRestorePost(monitorId, revisionId)

Restore Revision

Re-apply a revision\&#39;s snapshot to the monitor.  The restore itself is recorded as a new revision (&#x60;&#x60;Restored from vN&#x60;&#x60;) and audited (&#x60;&#x60;monitor.restore&#x60;&#x60;), so the history stays a truthful timeline. FK targets in the snapshot (escalation policy, group, probe agent) must still exist in the org — a 400 otherwise, never a dangling id.  The effective restored row (snapshot over stored values) is validated before it is applied: a snapshot that would leave a &#x60;&#x60;dns&#x60;&#x60; monitor agent-assigned is a 422, the same invariant create and PATCH enforce (issue #205), and the row is left completely unchanged.  The response carries the restored monitor\&#39;s header credentials masked for everyone but a human writer role — the same policy as the revision reads above and &#x60;&#x60;monitors._monitor_read&#x60;&#x60; (issue #227).

### Example

```ts
import {
  Configuration,
  MonitorsApi,
} from '@pulsegrid/sdk';
import type { RestoreRevisionApiV1MonitorsMonitorIdRevisionsRevisionIdRestorePostRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new MonitorsApi(config);

  const body = {
    // number
    monitorId: 56,
    // number
    revisionId: 56,
  } satisfies RestoreRevisionApiV1MonitorsMonitorIdRevisionsRevisionIdRestorePostRequest;

  try {
    const data = await api.restoreRevisionApiV1MonitorsMonitorIdRevisionsRevisionIdRestorePost(body);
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
| **revisionId** | `number` |  | [Defaults to `undefined`] |

### Return type

[**MonitorRead**](MonitorRead.md)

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


## updateMonitorApiV1MonitorsMonitorIdPatch

> MonitorRead updateMonitorApiV1MonitorsMonitorIdPatch(monitorId, monitorUpdateRequest)

Update Monitor

### Example

```ts
import {
  Configuration,
  MonitorsApi,
} from '@pulsegrid/sdk';
import type { UpdateMonitorApiV1MonitorsMonitorIdPatchRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new MonitorsApi(config);

  const body = {
    // number
    monitorId: 56,
    // MonitorUpdateRequest
    monitorUpdateRequest: ...,
  } satisfies UpdateMonitorApiV1MonitorsMonitorIdPatchRequest;

  try {
    const data = await api.updateMonitorApiV1MonitorsMonitorIdPatch(body);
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
| **monitorUpdateRequest** | [MonitorUpdateRequest](MonitorUpdateRequest.md) |  | |

### Return type

[**MonitorRead**](MonitorRead.md)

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

