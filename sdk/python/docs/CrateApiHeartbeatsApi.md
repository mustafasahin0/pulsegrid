# pulsegrid_sdk.CrateApiHeartbeatsApi

All URIs are relative to *http://localhost*

Method | HTTP request | Description
------------- | ------------- | -------------
[**create_heartbeat**](CrateApiHeartbeatsApi.md#create_heartbeat) | **POST** /api/v1/heartbeats | Create a heartbeat. Session-authenticated callers get 410 before any body parsing or insert; API-key callers (Terraform) create normally. The copilot bypasses this gate via &#x60;insert_heartbeat_in_tx&#x60;.
[**delete_heartbeat**](CrateApiHeartbeatsApi.md#delete_heartbeat) | **DELETE** /api/v1/heartbeats/{heartbeat_id} | Delete a heartbeat. The org-owned row resolves first (404), then session-authenticated callers get 410 — no transaction, delete, or audit row follows on the 410 path. API-key callers (Terraform) delete normally; the copilot bypasses via &#x60;delete_heartbeat_in_tx&#x60;.
[**heartbeat_ping_get**](CrateApiHeartbeatsApi.md#heartbeat_ping_get) | **GET** /api/v1/ping/{token} | Public check-in. Unauthenticated: the token is the credential. Rate limiting runs in &#x60;app.rs&#x60; middleware (token bucket first, then IP bucket), before this handler ever sees the request. The route is registered as two method-specific handlers sharing &#x60;record_ping&#x60;, so the GET form never stores a payload.
[**heartbeat_ping_post**](CrateApiHeartbeatsApi.md#heartbeat_ping_post) | **POST** /api/v1/ping/{token} | 
[**list_heartbeats**](CrateApiHeartbeatsApi.md#list_heartbeats) | **GET** /api/v1/heartbeats | 
[**update_heartbeat**](CrateApiHeartbeatsApi.md#update_heartbeat) | **PATCH** /api/v1/heartbeats/{heartbeat_id} | Present-fields-only PATCH; explicit null for any field is a 422, mirroring &#x60;HeartbeatUpdateRequest&#x60;&#39;s field validators. Update a heartbeat. The org-owned row resolves first (404), then session-authenticated callers get 410 — no body parsing, update, or audit row follows on the 410 path. API-key callers (Terraform) update normally; the copilot bypasses via &#x60;update_heartbeat_in_tx&#x60;.


# **create_heartbeat**
> HeartbeatRead create_heartbeat(body)

Create a heartbeat. Session-authenticated callers get 410 before any body parsing or insert; API-key callers (Terraform) create normally. The copilot bypasses this gate via `insert_heartbeat_in_tx`.

### Example

* Api Key Authentication (ApiKeyHeader):
* Bearer (JWT) Authentication (bearer_auth):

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

# Configure API key authorization: ApiKeyHeader
configuration.api_key['ApiKeyHeader'] = os.environ["API_KEY"]

# Uncomment below to setup prefix (e.g. Bearer) for API key, if needed
# configuration.api_key_prefix['ApiKeyHeader'] = 'Bearer'

# Configure Bearer authorization (JWT): bearer_auth
configuration = pulsegrid_sdk.Configuration(
    access_token = os.environ["BEARER_TOKEN"]
)

# Enter a context with an instance of the API client
with pulsegrid_sdk.ApiClient(configuration) as api_client:
    # Create an instance of the API class
    api_instance = pulsegrid_sdk.CrateApiHeartbeatsApi(api_client)
    body = None # object | Create heartbeat request

    try:
        # Create a heartbeat. Session-authenticated callers get 410 before any body parsing or insert; API-key callers (Terraform) create normally. The copilot bypasses this gate via `insert_heartbeat_in_tx`.
        api_response = api_instance.create_heartbeat(body)
        print("The response of CrateApiHeartbeatsApi->create_heartbeat:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling CrateApiHeartbeatsApi->create_heartbeat: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **body** | **object**| Create heartbeat request | 

### Return type

[**HeartbeatRead**](HeartbeatRead.md)

### Authorization

[ApiKeyHeader](../README.md#ApiKeyHeader), [bearer_auth](../README.md#bearer_auth)

### HTTP request headers

 - **Content-Type**: application/json
 - **Accept**: application/json

### HTTP response details

| Status code | Description | Response headers |
|-------------|-------------|------------------|
**201** | Create heartbeat (API-key callers only) |  -  |
**401** | Unauthorized |  -  |
**403** | Requires a writer role |  -  |
**410** | Manual heartbeat creation is deprecated for session callers; use the AI copilot |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to Model list]](../README.md#documentation-for-models) [[Back to README]](../README.md)

# **delete_heartbeat**
> delete_heartbeat(heartbeat_id)

Delete a heartbeat. The org-owned row resolves first (404), then session-authenticated callers get 410 — no transaction, delete, or audit row follows on the 410 path. API-key callers (Terraform) delete normally; the copilot bypasses via `delete_heartbeat_in_tx`.

### Example

* Api Key Authentication (ApiKeyHeader):
* Bearer (JWT) Authentication (bearer_auth):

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

# Configure API key authorization: ApiKeyHeader
configuration.api_key['ApiKeyHeader'] = os.environ["API_KEY"]

# Uncomment below to setup prefix (e.g. Bearer) for API key, if needed
# configuration.api_key_prefix['ApiKeyHeader'] = 'Bearer'

# Configure Bearer authorization (JWT): bearer_auth
configuration = pulsegrid_sdk.Configuration(
    access_token = os.environ["BEARER_TOKEN"]
)

# Enter a context with an instance of the API client
with pulsegrid_sdk.ApiClient(configuration) as api_client:
    # Create an instance of the API class
    api_instance = pulsegrid_sdk.CrateApiHeartbeatsApi(api_client)
    heartbeat_id = 56 # int | 

    try:
        # Delete a heartbeat. The org-owned row resolves first (404), then session-authenticated callers get 410 — no transaction, delete, or audit row follows on the 410 path. API-key callers (Terraform) delete normally; the copilot bypasses via `delete_heartbeat_in_tx`.
        api_instance.delete_heartbeat(heartbeat_id)
    except Exception as e:
        print("Exception when calling CrateApiHeartbeatsApi->delete_heartbeat: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **heartbeat_id** | **int**|  | 

### Return type

void (empty response body)

### Authorization

[ApiKeyHeader](../README.md#ApiKeyHeader), [bearer_auth](../README.md#bearer_auth)

### HTTP request headers

 - **Content-Type**: Not defined
 - **Accept**: Not defined

### HTTP response details

| Status code | Description | Response headers |
|-------------|-------------|------------------|
**204** | Delete heartbeat (API-key callers only) |  -  |
**401** | Unauthorized |  -  |
**403** | Requires a writer role |  -  |
**404** | Resource not found |  -  |
**410** | Manual heartbeat deletion is deprecated for session callers; use the AI copilot |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to Model list]](../README.md#documentation-for-models) [[Back to README]](../README.md)

# **heartbeat_ping_get**
> HeartbeatPingResponse heartbeat_ping_get(token)

Public check-in. Unauthenticated: the token is the credential. Rate limiting runs in `app.rs` middleware (token bucket first, then IP bucket), before this handler ever sees the request. The route is registered as two method-specific handlers sharing `record_ping`, so the GET form never stores a payload.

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
    api_instance = pulsegrid_sdk.CrateApiHeartbeatsApi(api_client)
    token = 'token_example' # str | 

    try:
        # Public check-in. Unauthenticated: the token is the credential. Rate limiting runs in `app.rs` middleware (token bucket first, then IP bucket), before this handler ever sees the request. The route is registered as two method-specific handlers sharing `record_ping`, so the GET form never stores a payload.
        api_response = api_instance.heartbeat_ping_get(token)
        print("The response of CrateApiHeartbeatsApi->heartbeat_ping_get:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling CrateApiHeartbeatsApi->heartbeat_ping_get: %s\n" % e)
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
**200** | Heartbeat ping get |  -  |
**404** | Resource not found |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to Model list]](../README.md#documentation-for-models) [[Back to README]](../README.md)

# **heartbeat_ping_post**
> HeartbeatPingResponse heartbeat_ping_post(token, body)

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
    api_instance = pulsegrid_sdk.CrateApiHeartbeatsApi(api_client)
    token = 'token_example' # str | 
    body = None # object | Heartbeat ping post request

    try:
        api_response = api_instance.heartbeat_ping_post(token, body)
        print("The response of CrateApiHeartbeatsApi->heartbeat_ping_post:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling CrateApiHeartbeatsApi->heartbeat_ping_post: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **token** | **str**|  | 
 **body** | **object**| Heartbeat ping post request | 

### Return type

[**HeartbeatPingResponse**](HeartbeatPingResponse.md)

### Authorization

No authorization required

### HTTP request headers

 - **Content-Type**: application/json
 - **Accept**: application/json

### HTTP response details

| Status code | Description | Response headers |
|-------------|-------------|------------------|
**201** | Heartbeat ping post |  -  |
**404** | Resource not found |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to Model list]](../README.md#documentation-for-models) [[Back to README]](../README.md)

# **list_heartbeats**
> List[HeartbeatRead] list_heartbeats()

### Example

* Api Key Authentication (ApiKeyHeader):
* Bearer (JWT) Authentication (bearer_auth):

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

# Configure API key authorization: ApiKeyHeader
configuration.api_key['ApiKeyHeader'] = os.environ["API_KEY"]

# Uncomment below to setup prefix (e.g. Bearer) for API key, if needed
# configuration.api_key_prefix['ApiKeyHeader'] = 'Bearer'

# Configure Bearer authorization (JWT): bearer_auth
configuration = pulsegrid_sdk.Configuration(
    access_token = os.environ["BEARER_TOKEN"]
)

# Enter a context with an instance of the API client
with pulsegrid_sdk.ApiClient(configuration) as api_client:
    # Create an instance of the API class
    api_instance = pulsegrid_sdk.CrateApiHeartbeatsApi(api_client)

    try:
        api_response = api_instance.list_heartbeats()
        print("The response of CrateApiHeartbeatsApi->list_heartbeats:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling CrateApiHeartbeatsApi->list_heartbeats: %s\n" % e)
```



### Parameters

This endpoint does not need any parameter.

### Return type

[**List[HeartbeatRead]**](HeartbeatRead.md)

### Authorization

[ApiKeyHeader](../README.md#ApiKeyHeader), [bearer_auth](../README.md#bearer_auth)

### HTTP request headers

 - **Content-Type**: Not defined
 - **Accept**: application/json

### HTTP response details

| Status code | Description | Response headers |
|-------------|-------------|------------------|
**200** | List heartbeats |  -  |
**401** | Unauthorized |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to Model list]](../README.md#documentation-for-models) [[Back to README]](../README.md)

# **update_heartbeat**
> HeartbeatRead update_heartbeat(heartbeat_id, body)

Present-fields-only PATCH; explicit null for any field is a 422, mirroring `HeartbeatUpdateRequest`'s field validators. Update a heartbeat. The org-owned row resolves first (404), then session-authenticated callers get 410 — no body parsing, update, or audit row follows on the 410 path. API-key callers (Terraform) update normally; the copilot bypasses via `update_heartbeat_in_tx`.

### Example

* Api Key Authentication (ApiKeyHeader):
* Bearer (JWT) Authentication (bearer_auth):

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

# Configure API key authorization: ApiKeyHeader
configuration.api_key['ApiKeyHeader'] = os.environ["API_KEY"]

# Uncomment below to setup prefix (e.g. Bearer) for API key, if needed
# configuration.api_key_prefix['ApiKeyHeader'] = 'Bearer'

# Configure Bearer authorization (JWT): bearer_auth
configuration = pulsegrid_sdk.Configuration(
    access_token = os.environ["BEARER_TOKEN"]
)

# Enter a context with an instance of the API client
with pulsegrid_sdk.ApiClient(configuration) as api_client:
    # Create an instance of the API class
    api_instance = pulsegrid_sdk.CrateApiHeartbeatsApi(api_client)
    heartbeat_id = 56 # int | 
    body = None # object | Update heartbeat request

    try:
        # Present-fields-only PATCH; explicit null for any field is a 422, mirroring `HeartbeatUpdateRequest`'s field validators. Update a heartbeat. The org-owned row resolves first (404), then session-authenticated callers get 410 — no body parsing, update, or audit row follows on the 410 path. API-key callers (Terraform) update normally; the copilot bypasses via `update_heartbeat_in_tx`.
        api_response = api_instance.update_heartbeat(heartbeat_id, body)
        print("The response of CrateApiHeartbeatsApi->update_heartbeat:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling CrateApiHeartbeatsApi->update_heartbeat: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **heartbeat_id** | **int**|  | 
 **body** | **object**| Update heartbeat request | 

### Return type

[**HeartbeatRead**](HeartbeatRead.md)

### Authorization

[ApiKeyHeader](../README.md#ApiKeyHeader), [bearer_auth](../README.md#bearer_auth)

### HTTP request headers

 - **Content-Type**: application/json
 - **Accept**: application/json

### HTTP response details

| Status code | Description | Response headers |
|-------------|-------------|------------------|
**200** | Update heartbeat (API-key callers only) |  -  |
**401** | Unauthorized |  -  |
**403** | Requires a writer role |  -  |
**404** | Resource not found |  -  |
**410** | Manual heartbeat edits are deprecated for session callers; use the AI copilot |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to Model list]](../README.md#documentation-for-models) [[Back to README]](../README.md)

