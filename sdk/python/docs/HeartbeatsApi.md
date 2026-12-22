# pulsegrid_sdk.HeartbeatsApi

All URIs are relative to *http://localhost*

Method | HTTP request | Description
------------- | ------------- | -------------
[**create_heartbeat_api_v1_heartbeats_post**](HeartbeatsApi.md#create_heartbeat_api_v1_heartbeats_post) | **POST** /api/v1/heartbeats | Create Heartbeat
[**delete_heartbeat_api_v1_heartbeats_heartbeat_id_delete**](HeartbeatsApi.md#delete_heartbeat_api_v1_heartbeats_heartbeat_id_delete) | **DELETE** /api/v1/heartbeats/{heartbeat_id} | Delete Heartbeat
[**heartbeat_ping_api_v1_ping_token_get**](HeartbeatsApi.md#heartbeat_ping_api_v1_ping_token_get) | **GET** /api/v1/ping/{token} | Heartbeat Ping
[**heartbeat_ping_api_v1_ping_token_get2**](HeartbeatsApi.md#heartbeat_ping_api_v1_ping_token_get2) | **POST** /api/v1/ping/{token} | Heartbeat Ping
[**list_heartbeats_api_v1_heartbeats_get**](HeartbeatsApi.md#list_heartbeats_api_v1_heartbeats_get) | **GET** /api/v1/heartbeats | List Heartbeats
[**update_heartbeat_api_v1_heartbeats_heartbeat_id_patch**](HeartbeatsApi.md#update_heartbeat_api_v1_heartbeats_heartbeat_id_patch) | **PATCH** /api/v1/heartbeats/{heartbeat_id} | Update Heartbeat


# **create_heartbeat_api_v1_heartbeats_post**
> HeartbeatRead create_heartbeat_api_v1_heartbeats_post(heartbeat_create_request)

Create Heartbeat

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.heartbeat_create_request import HeartbeatCreateRequest
from pulsegrid_sdk.models.heartbeat_read import HeartbeatRead
from pulsegrid_sdk.rest import ApiException
from pprint import pprint

# Defining the host is optional and defaults to http://localhost
# See configuration.py for a list of all supported configuration parameters.
configuration = pulsegrid_sdk.Configuration(
    host = "http://localhost"
)

# The client must configure the authentication and authorization parameters
# in accordance with the API server security policy.
# Examples for each auth method are provided below, use the example that
# satisfies your auth use case.

# Configure API key authorization: APIKeyHeader
configuration.api_key['APIKeyHeader'] = os.environ["API_KEY"]

# Uncomment below to setup prefix (e.g. Bearer) for API key, if needed
# configuration.api_key_prefix['APIKeyHeader'] = 'Bearer'

configuration.access_token = os.environ["ACCESS_TOKEN"]

# Enter a context with an instance of the API client
with pulsegrid_sdk.ApiClient(configuration) as api_client:
    # Create an instance of the API class
    api_instance = pulsegrid_sdk.HeartbeatsApi(api_client)
    heartbeat_create_request = pulsegrid_sdk.HeartbeatCreateRequest() # HeartbeatCreateRequest | 

    try:
        # Create Heartbeat
        api_response = api_instance.create_heartbeat_api_v1_heartbeats_post(heartbeat_create_request)
        print("The response of HeartbeatsApi->create_heartbeat_api_v1_heartbeats_post:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling HeartbeatsApi->create_heartbeat_api_v1_heartbeats_post: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **heartbeat_create_request** | [**HeartbeatCreateRequest**](HeartbeatCreateRequest.md)|  | 

### Return type

[**HeartbeatRead**](HeartbeatRead.md)

### Authorization

[APIKeyHeader](../README.md#APIKeyHeader), [OAuth2PasswordBearer](../README.md#OAuth2PasswordBearer)

### HTTP request headers

 - **Content-Type**: application/json
 - **Accept**: application/json

### HTTP response details

| Status code | Description | Response headers |
|-------------|-------------|------------------|
**201** | Successful Response |  -  |
**422** | Validation Error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to Model list]](../README.md#documentation-for-models) [[Back to README]](../README.md)

# **delete_heartbeat_api_v1_heartbeats_heartbeat_id_delete**
> delete_heartbeat_api_v1_heartbeats_heartbeat_id_delete(heartbeat_id)

Delete Heartbeat

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

```python
import pulsegrid_sdk
from pulsegrid_sdk.rest import ApiException
from pprint import pprint

# Defining the host is optional and defaults to http://localhost
# See configuration.py for a list of all supported configuration parameters.
configuration = pulsegrid_sdk.Configuration(
    host = "http://localhost"
)

# The client must configure the authentication and authorization parameters
# in accordance with the API server security policy.
# Examples for each auth method are provided below, use the example that
# satisfies your auth use case.

# Configure API key authorization: APIKeyHeader
configuration.api_key['APIKeyHeader'] = os.environ["API_KEY"]

# Uncomment below to setup prefix (e.g. Bearer) for API key, if needed
# configuration.api_key_prefix['APIKeyHeader'] = 'Bearer'

configuration.access_token = os.environ["ACCESS_TOKEN"]

# Enter a context with an instance of the API client
with pulsegrid_sdk.ApiClient(configuration) as api_client:
    # Create an instance of the API class
    api_instance = pulsegrid_sdk.HeartbeatsApi(api_client)
    heartbeat_id = 56 # int | 

    try:
        # Delete Heartbeat
        api_instance.delete_heartbeat_api_v1_heartbeats_heartbeat_id_delete(heartbeat_id)
    except Exception as e:
        print("Exception when calling HeartbeatsApi->delete_heartbeat_api_v1_heartbeats_heartbeat_id_delete: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **heartbeat_id** | **int**|  | 

### Return type

void (empty response body)

### Authorization

[APIKeyHeader](../README.md#APIKeyHeader), [OAuth2PasswordBearer](../README.md#OAuth2PasswordBearer)

### HTTP request headers

 - **Content-Type**: Not defined
 - **Accept**: application/json

### HTTP response details

| Status code | Description | Response headers |
|-------------|-------------|------------------|
**204** | Successful Response |  -  |
**422** | Validation Error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to Model list]](../README.md#documentation-for-models) [[Back to README]](../README.md)

# **heartbeat_ping_api_v1_ping_token_get**
> HeartbeatPingResponse heartbeat_ping_api_v1_ping_token_get(token)

Heartbeat Ping

Record one check-in for the heartbeat owning *token*.

Unknown or deactivated tokens get a 404 (existence is not leaked). GET
is the one-liner cron form; POST bodies are stored (truncated) in
``last_payload`` for debugging. A check-in flips the heartbeat ``up``
and auto-resolves any open incident for it.

### Example


```python
import pulsegrid_sdk
from pulsegrid_sdk.models.heartbeat_ping_response import HeartbeatPingResponse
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
    api_instance = pulsegrid_sdk.HeartbeatsApi(api_client)
    token = 'token_example' # str | 

    try:
        # Heartbeat Ping
        api_response = api_instance.heartbeat_ping_api_v1_ping_token_get(token)
        print("The response of HeartbeatsApi->heartbeat_ping_api_v1_ping_token_get:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling HeartbeatsApi->heartbeat_ping_api_v1_ping_token_get: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **token** | **str**|  | 

### Return type

[**HeartbeatPingResponse**](HeartbeatPingResponse.md)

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

# **heartbeat_ping_api_v1_ping_token_get2**
> HeartbeatPingResponse heartbeat_ping_api_v1_ping_token_get2(token)

Heartbeat Ping

Record one check-in for the heartbeat owning *token*.

Unknown or deactivated tokens get a 404 (existence is not leaked). GET
is the one-liner cron form; POST bodies are stored (truncated) in
``last_payload`` for debugging. A check-in flips the heartbeat ``up``
and auto-resolves any open incident for it.

### Example


```python
import pulsegrid_sdk
from pulsegrid_sdk.models.heartbeat_ping_response import HeartbeatPingResponse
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
    api_instance = pulsegrid_sdk.HeartbeatsApi(api_client)
    token = 'token_example' # str | 

    try:
        # Heartbeat Ping
        api_response = api_instance.heartbeat_ping_api_v1_ping_token_get2(token)
        print("The response of HeartbeatsApi->heartbeat_ping_api_v1_ping_token_get2:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling HeartbeatsApi->heartbeat_ping_api_v1_ping_token_get2: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **token** | **str**|  | 

### Return type

[**HeartbeatPingResponse**](HeartbeatPingResponse.md)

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

# **list_heartbeats_api_v1_heartbeats_get**
> List[HeartbeatRead] list_heartbeats_api_v1_heartbeats_get()

List Heartbeats

Issue #76: member-facing read — the ping-URL secret is masked for
everyone but a human writer role that configures the cron job (a
write-scoped key's synthetic admin membership is masked too).

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.heartbeat_read import HeartbeatRead
from pulsegrid_sdk.rest import ApiException
from pprint import pprint

# Defining the host is optional and defaults to http://localhost
# See configuration.py for a list of all supported configuration parameters.
configuration = pulsegrid_sdk.Configuration(
    host = "http://localhost"
)

# The client must configure the authentication and authorization parameters
# in accordance with the API server security policy.
# Examples for each auth method are provided below, use the example that
# satisfies your auth use case.

# Configure API key authorization: APIKeyHeader
configuration.api_key['APIKeyHeader'] = os.environ["API_KEY"]

# Uncomment below to setup prefix (e.g. Bearer) for API key, if needed
# configuration.api_key_prefix['APIKeyHeader'] = 'Bearer'

configuration.access_token = os.environ["ACCESS_TOKEN"]

# Enter a context with an instance of the API client
with pulsegrid_sdk.ApiClient(configuration) as api_client:
    # Create an instance of the API class
    api_instance = pulsegrid_sdk.HeartbeatsApi(api_client)

    try:
        # List Heartbeats
        api_response = api_instance.list_heartbeats_api_v1_heartbeats_get()
        print("The response of HeartbeatsApi->list_heartbeats_api_v1_heartbeats_get:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling HeartbeatsApi->list_heartbeats_api_v1_heartbeats_get: %s\n" % e)
```



### Parameters

This endpoint does not need any parameter.

### Return type

[**List[HeartbeatRead]**](HeartbeatRead.md)

### Authorization

[APIKeyHeader](../README.md#APIKeyHeader), [OAuth2PasswordBearer](../README.md#OAuth2PasswordBearer)

### HTTP request headers

 - **Content-Type**: Not defined
 - **Accept**: application/json

### HTTP response details

| Status code | Description | Response headers |
|-------------|-------------|------------------|
**200** | Successful Response |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to Model list]](../README.md#documentation-for-models) [[Back to README]](../README.md)

# **update_heartbeat_api_v1_heartbeats_heartbeat_id_patch**
> HeartbeatRead update_heartbeat_api_v1_heartbeats_heartbeat_id_patch(heartbeat_id, heartbeat_update_request)

Update Heartbeat

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.heartbeat_read import HeartbeatRead
from pulsegrid_sdk.models.heartbeat_update_request import HeartbeatUpdateRequest
from pulsegrid_sdk.rest import ApiException
from pprint import pprint

# Defining the host is optional and defaults to http://localhost
# See configuration.py for a list of all supported configuration parameters.
configuration = pulsegrid_sdk.Configuration(
    host = "http://localhost"
)

# The client must configure the authentication and authorization parameters
# in accordance with the API server security policy.
# Examples for each auth method are provided below, use the example that
# satisfies your auth use case.

# Configure API key authorization: APIKeyHeader
configuration.api_key['APIKeyHeader'] = os.environ["API_KEY"]

# Uncomment below to setup prefix (e.g. Bearer) for API key, if needed
# configuration.api_key_prefix['APIKeyHeader'] = 'Bearer'

configuration.access_token = os.environ["ACCESS_TOKEN"]

# Enter a context with an instance of the API client
with pulsegrid_sdk.ApiClient(configuration) as api_client:
    # Create an instance of the API class
    api_instance = pulsegrid_sdk.HeartbeatsApi(api_client)
    heartbeat_id = 56 # int | 
    heartbeat_update_request = pulsegrid_sdk.HeartbeatUpdateRequest() # HeartbeatUpdateRequest | 

    try:
        # Update Heartbeat
        api_response = api_instance.update_heartbeat_api_v1_heartbeats_heartbeat_id_patch(heartbeat_id, heartbeat_update_request)
        print("The response of HeartbeatsApi->update_heartbeat_api_v1_heartbeats_heartbeat_id_patch:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling HeartbeatsApi->update_heartbeat_api_v1_heartbeats_heartbeat_id_patch: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **heartbeat_id** | **int**|  | 
 **heartbeat_update_request** | [**HeartbeatUpdateRequest**](HeartbeatUpdateRequest.md)|  | 

### Return type

[**HeartbeatRead**](HeartbeatRead.md)

### Authorization

[APIKeyHeader](../README.md#APIKeyHeader), [OAuth2PasswordBearer](../README.md#OAuth2PasswordBearer)

### HTTP request headers

 - **Content-Type**: application/json
 - **Accept**: application/json

### HTTP response details

| Status code | Description | Response headers |
|-------------|-------------|------------------|
**200** | Successful Response |  -  |
**422** | Validation Error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to Model list]](../README.md#documentation-for-models) [[Back to README]](../README.md)

