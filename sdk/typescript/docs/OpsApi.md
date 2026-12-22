# OpsApi

All URIs are relative to *http://localhost*

| Method | HTTP request | Description |
|------------- | ------------- | -------------|
| [**healthApiHealthGet**](OpsApi.md#healthapihealthget) | **GET** /api/health | Health |
| [**metricsApiMetricsGet**](OpsApi.md#metricsapimetricsget) | **GET** /api/metrics | Metrics |
| [**readyApiReadyGet**](OpsApi.md#readyapireadyget) | **GET** /api/ready | Ready |



## healthApiHealthGet

> { [key: string]: any | null; } healthApiHealthGet()

Health

Liveness probe — process is up.

### Example

```ts
import {
  Configuration,
  OpsApi,
} from '@pulsegrid/sdk';
import type { HealthApiHealthGetRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const api = new OpsApi();

  try {
    const data = await api.healthApiHealthGet();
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

**{ [key: string]: any | null; }**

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


## metricsApiMetricsGet

> any metricsApiMetricsGet(authorization)

Metrics

Prometheus scrape endpoint — requires &#x60;&#x60;METRICS_TOKEN&#x60;&#x60; (issue #94).  nginx proxies every &#x60;&#x60;/api/&#x60;&#x60; path and the backend port is published on loopback, so an unguarded handler here was reachable anonymously from both entry points and leaked the default collector series (GC counters and &#x60;&#x60;python_info&#x60;&#x60;\&#39;s implementation/version — fingerprinting and capacity-probing material).  The guard lives in the handler rather than in the proxy so a request is checked no matter how it arrived. Unconfigured fails closed (403): an empty &#x60;&#x60;METRICS_TOKEN&#x60;&#x60; disables the endpoint instead of opening it.

### Example

```ts
import {
  Configuration,
  OpsApi,
} from '@pulsegrid/sdk';
import type { MetricsApiMetricsGetRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const api = new OpsApi();

  const body = {
    // string (optional)
    authorization: authorization_example,
  } satisfies MetricsApiMetricsGetRequest;

  try {
    const data = await api.metricsApiMetricsGet(body);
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
| **authorization** | `string` |  | [Optional] [Defaults to `undefined`] |

### Return type

**any**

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


## readyApiReadyGet

> any readyApiReadyGet()

Ready

Readiness probe — database and Redis reachable.

### Example

```ts
import {
  Configuration,
  OpsApi,
} from '@pulsegrid/sdk';
import type { ReadyApiReadyGetRequest } from '@pulsegrid/sdk';

async function example() {
  console.log("🚀 Testing @pulsegrid/sdk SDK...");
  const api = new OpsApi();

  try {
    const data = await api.readyApiReadyGet();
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

No authorization required

### HTTP request headers

- **Content-Type**: Not defined
- **Accept**: `application/json`


### HTTP response details
| Status code | Description | Response headers |
|-------------|-------------|------------------|
| **200** | Successful Response |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)

