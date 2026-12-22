# IncidentClustersApi

All URIs are relative to *http://localhost*

| Method | HTTP request | Description |
|------------- | ------------- | -------------|
| [**getIncidentClusterApiV1IncidentClustersClusterIdGet**](IncidentClustersApi.md#getincidentclusterapiv1incidentclustersclusteridget) | **GET** /api/v1/incident-clusters/{cluster_id} | Get Incident Cluster |
| [**listIncidentClustersApiV1IncidentClustersGet**](IncidentClustersApi.md#listincidentclustersapiv1incidentclustersget) | **GET** /api/v1/incident-clusters | List Incident Clusters |



## getIncidentClusterApiV1IncidentClustersClusterIdGet

> IncidentClusterRead getIncidentClusterApiV1IncidentClustersClusterIdGet(clusterId)

Get Incident Cluster

One recurring-incident pattern (404 across orgs, V11.2).

### Example

```ts
import {
  Configuration,
  IncidentClustersApi,
} from '@pulsegrid/sdk';
import type { GetIncidentClusterApiV1IncidentClustersClusterIdGetRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new IncidentClustersApi(config);

  const body = {
    // number
    clusterId: 56,
  } satisfies GetIncidentClusterApiV1IncidentClustersClusterIdGetRequest;

  try {
    const data = await api.getIncidentClusterApiV1IncidentClustersClusterIdGet(body);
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
| **clusterId** | `number` |  | [Defaults to `undefined`] |

### Return type

[**IncidentClusterRead**](IncidentClusterRead.md)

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


## listIncidentClustersApiV1IncidentClustersGet

> Array&lt;IncidentClusterRead&gt; listIncidentClustersApiV1IncidentClustersGet(days)

List Incident Clusters

Recurring-incident patterns, most-recurring first (V11.2).  &#x60;&#x60;days&#x60;&#x60; bounds how far back &#x60;&#x60;last_seen&#x60;&#x60; may fall — a pattern whose latest occurrence is older than the window drops out.

### Example

```ts
import {
  Configuration,
  IncidentClustersApi,
} from '@pulsegrid/sdk';
import type { ListIncidentClustersApiV1IncidentClustersGetRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const config = new Configuration({ 
    // To configure API key authorization: APIKeyHeader
    apiKey: "YOUR API KEY",
    // To configure OAuth2 access token for authorization: OAuth2PasswordBearer password
    accessToken: "YOUR ACCESS TOKEN",
  });
  const api = new IncidentClustersApi(config);

  const body = {
    // number (optional)
    days: 56,
  } satisfies ListIncidentClustersApiV1IncidentClustersGetRequest;

  try {
    const data = await api.listIncidentClustersApiV1IncidentClustersGet(body);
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
| **days** | `number` |  | [Optional] [Defaults to `90`] |

### Return type

[**Array&lt;IncidentClusterRead&gt;**](IncidentClusterRead.md)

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

