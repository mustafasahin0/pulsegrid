# pulsegrid_sdk.OpsApi

All URIs are relative to *http://localhost*

Method | HTTP request | Description
------------- | ------------- | -------------
[**health_api_health_get**](OpsApi.md#health_api_health_get) | **GET** /api/health | Health
[**metrics_api_metrics_get**](OpsApi.md#metrics_api_metrics_get) | **GET** /api/metrics | Metrics
[**ready_api_ready_get**](OpsApi.md#ready_api_ready_get) | **GET** /api/ready | Ready


# **health_api_health_get**
> Dict[str, Optional[object]] health_api_health_get()

Health

Liveness probe — process is up.

### Example


```python
import pulsegrid_sdk
from pulsegrid_sdk.rest import ApiException
from pprint import pprint

# Defining the host is optional and defaults to http://localhost
# See configuration.py for a list of all supported configuration parameters.
configuration = pulsegrid_sdk.Configuration(
    host = "http://localhost"
)


# Enter a context with an instance of the API client
with pulsegrid_sdk.ApiClient(configuration) as api_client:
    # Create an instance of the API class
    api_instance = pulsegrid_sdk.OpsApi(api_client)

    try:
        # Health
        api_response = api_instance.health_api_health_get()
        print("The response of OpsApi->health_api_health_get:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling OpsApi->health_api_health_get: %s\n" % e)
```



### Parameters

This endpoint does not need any parameter.

### Return type

**Dict[str, Optional[object]]**

### Authorization

No authorization required

### HTTP request headers

 - **Content-Type**: Not defined
 - **Accept**: application/json

### HTTP response details

| Status code | Description | Response headers |
|-------------|-------------|------------------|
**200** | Successful Response |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to Model list]](../README.md#documentation-for-models) [[Back to README]](../README.md)

# **metrics_api_metrics_get**
> object metrics_api_metrics_get(authorization=authorization)

Metrics

Prometheus scrape endpoint — requires ``METRICS_TOKEN`` (issue #94).

nginx proxies every ``/api/`` path and the backend port is published on
loopback, so an unguarded handler here was reachable anonymously from
both entry points and leaked the default collector series (GC counters
and ``python_info``'s implementation/version — fingerprinting and
capacity-probing material).

The guard lives in the handler rather than in the proxy so a request is
checked no matter how it arrived. Unconfigured fails closed (403): an
empty ``METRICS_TOKEN`` disables the endpoint instead of opening it.

### Example


```python
import pulsegrid_sdk
from pulsegrid_sdk.rest import ApiException
from pprint import pprint

# Defining the host is optional and defaults to http://localhost
# See configuration.py for a list of all supported configuration parameters.
configuration = pulsegrid_sdk.Configuration(
    host = "http://localhost"
)


# Enter a context with an instance of the API client
with pulsegrid_sdk.ApiClient(configuration) as api_client:
    # Create an instance of the API class
    api_instance = pulsegrid_sdk.OpsApi(api_client)
    authorization = 'authorization_example' # str |  (optional)

    try:
        # Metrics
        api_response = api_instance.metrics_api_metrics_get(authorization=authorization)
        print("The response of OpsApi->metrics_api_metrics_get:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling OpsApi->metrics_api_metrics_get: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **authorization** | **str**|  | [optional] 

### Return type

**object**

### Authorization

No authorization required

### HTTP request headers

 - **Content-Type**: Not defined
 - **Accept**: application/json

### HTTP response details

| Status code | Description | Response headers |
|-------------|-------------|------------------|
**200** | Successful Response |  -  |
**422** | Validation Error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to Model list]](../README.md#documentation-for-models) [[Back to README]](../README.md)

# **ready_api_ready_get**
> object ready_api_ready_get()

Ready

Readiness probe — database and Redis reachable.

### Example


```python
import pulsegrid_sdk
from pulsegrid_sdk.rest import ApiException
from pprint import pprint

# Defining the host is optional and defaults to http://localhost
# See configuration.py for a list of all supported configuration parameters.
configuration = pulsegrid_sdk.Configuration(
    host = "http://localhost"
)


# Enter a context with an instance of the API client
with pulsegrid_sdk.ApiClient(configuration) as api_client:
    # Create an instance of the API class
    api_instance = pulsegrid_sdk.OpsApi(api_client)

    try:
        # Ready
        api_response = api_instance.ready_api_ready_get()
        print("The response of OpsApi->ready_api_ready_get:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling OpsApi->ready_api_ready_get: %s\n" % e)
```



### Parameters

This endpoint does not need any parameter.

### Return type

**object**

### Authorization

No authorization required

### HTTP request headers

 - **Content-Type**: Not defined
 - **Accept**: application/json

### HTTP response details

| Status code | Description | Response headers |
|-------------|-------------|------------------|
**200** | Successful Response |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to Model list]](../README.md#documentation-for-models) [[Back to README]](../README.md)

