# pulsegrid_sdk.CrateApiProbeAgentsApi

All URIs are relative to *http://localhost*

Method | HTTP request | Description
------------- | ------------- | -------------
[**create_probe_agent**](CrateApiProbeAgentsApi.md#create_probe_agent) | **POST** /api/v1/probe-agents | 
[**delete_probe_agent**](CrateApiProbeAgentsApi.md#delete_probe_agent) | **DELETE** /api/v1/probe-agents/{agent_id} | 
[**enroll_probe_agent**](CrateApiProbeAgentsApi.md#enroll_probe_agent) | **POST** /api/v1/probe-agents/enroll | 
[**list_probe_agent_jobs**](CrateApiProbeAgentsApi.md#list_probe_agent_jobs) | **GET** /api/v1/probe-agents/me/jobs | 
[**list_probe_agents**](CrateApiProbeAgentsApi.md#list_probe_agents) | **GET** /api/v1/probe-agents | 
[**post_probe_agent_result**](CrateApiProbeAgentsApi.md#post_probe_agent_result) | **POST** /api/v1/probe-agents/me/results | 
[**probe_agent_heartbeat**](CrateApiProbeAgentsApi.md#probe_agent_heartbeat) | **POST** /api/v1/probe-agents/me/heartbeat | 
[**rotate_probe_agent_signing_key**](CrateApiProbeAgentsApi.md#rotate_probe_agent_signing_key) | **POST** /api/v1/probe-agents/{agent_id}/rotate-signing-key | 
[**update_probe_agent**](CrateApiProbeAgentsApi.md#update_probe_agent) | **PATCH** /api/v1/probe-agents/{agent_id} | 


# **create_probe_agent**
> object create_probe_agent(body)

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
    api_instance = pulsegrid_sdk.CrateApiProbeAgentsApi(api_client)
    body = None # object | Create probe agent request

    try:
        api_response = api_instance.create_probe_agent(body)
        print("The response of CrateApiProbeAgentsApi->create_probe_agent:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling CrateApiProbeAgentsApi->create_probe_agent: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **body** | **object**| Create probe agent request | 

### Return type

**object**

### Authorization

[ApiKeyHeader](../README.md#ApiKeyHeader), [bearer_auth](../README.md#bearer_auth)

### HTTP request headers

 - **Content-Type**: application/json
 - **Accept**: application/json

### HTTP response details

| Status code | Description | Response headers |
|-------------|-------------|------------------|
**201** | Create probe agent |  -  |
**401** | Unauthorized |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to Model list]](../README.md#documentation-for-models) [[Back to README]](../README.md)

# **delete_probe_agent**
> delete_probe_agent(agent_id)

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
    api_instance = pulsegrid_sdk.CrateApiProbeAgentsApi(api_client)
    agent_id = 56 # int | 

    try:
        api_instance.delete_probe_agent(agent_id)
    except Exception as e:
        print("Exception when calling CrateApiProbeAgentsApi->delete_probe_agent: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **agent_id** | **int**|  | 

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
**204** | Delete probe agent |  -  |
**401** | Unauthorized |  -  |
**404** | Resource not found |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to Model list]](../README.md#documentation-for-models) [[Back to README]](../README.md)

# **enroll_probe_agent**
> ProbeAgentEnrolled enroll_probe_agent(body)

### Example


```python
import pulsegrid_sdk
from pulsegrid_sdk.models.probe_agent_enrolled import ProbeAgentEnrolled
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
    api_instance = pulsegrid_sdk.CrateApiProbeAgentsApi(api_client)
    body = None # object | Enroll probe agent request

    try:
        api_response = api_instance.enroll_probe_agent(body)
        print("The response of CrateApiProbeAgentsApi->enroll_probe_agent:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling CrateApiProbeAgentsApi->enroll_probe_agent: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **body** | **object**| Enroll probe agent request | 

### Return type

[**ProbeAgentEnrolled**](ProbeAgentEnrolled.md)

### Authorization

No authorization required

### HTTP request headers

 - **Content-Type**: application/json
 - **Accept**: application/json

### HTTP response details

| Status code | Description | Response headers |
|-------------|-------------|------------------|
**201** | Enroll probe agent |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to Model list]](../README.md#documentation-for-models) [[Back to README]](../README.md)

# **list_probe_agent_jobs**
> List[ProbeAgentJobRead] list_probe_agent_jobs(body)

### Example


```python
import pulsegrid_sdk
from pulsegrid_sdk.models.probe_agent_job_read import ProbeAgentJobRead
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
    api_instance = pulsegrid_sdk.CrateApiProbeAgentsApi(api_client)
    body = None # object | List probe agent jobs request

    try:
        api_response = api_instance.list_probe_agent_jobs(body)
        print("The response of CrateApiProbeAgentsApi->list_probe_agent_jobs:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling CrateApiProbeAgentsApi->list_probe_agent_jobs: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **body** | **object**| List probe agent jobs request | 

### Return type

[**List[ProbeAgentJobRead]**](ProbeAgentJobRead.md)

### Authorization

No authorization required

### HTTP request headers

 - **Content-Type**: application/json
 - **Accept**: application/json

### HTTP response details

| Status code | Description | Response headers |
|-------------|-------------|------------------|
**200** | List probe agent jobs |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to Model list]](../README.md#documentation-for-models) [[Back to README]](../README.md)

# **list_probe_agents**
> List[ProbeAgentRead] list_probe_agents()

### Example

* Api Key Authentication (ApiKeyHeader):
* Bearer (JWT) Authentication (bearer_auth):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.probe_agent_read import ProbeAgentRead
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
    api_instance = pulsegrid_sdk.CrateApiProbeAgentsApi(api_client)

    try:
        api_response = api_instance.list_probe_agents()
        print("The response of CrateApiProbeAgentsApi->list_probe_agents:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling CrateApiProbeAgentsApi->list_probe_agents: %s\n" % e)
```



### Parameters

This endpoint does not need any parameter.

### Return type

[**List[ProbeAgentRead]**](ProbeAgentRead.md)

### Authorization

[ApiKeyHeader](../README.md#ApiKeyHeader), [bearer_auth](../README.md#bearer_auth)

### HTTP request headers

 - **Content-Type**: Not defined
 - **Accept**: application/json

### HTTP response details

| Status code | Description | Response headers |
|-------------|-------------|------------------|
**200** | List probe agents |  -  |
**401** | Unauthorized |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to Model list]](../README.md#documentation-for-models) [[Back to README]](../README.md)

# **post_probe_agent_result**
> ProbeAgentResultCreated post_probe_agent_result(body)

### Example


```python
import pulsegrid_sdk
from pulsegrid_sdk.models.probe_agent_result_created import ProbeAgentResultCreated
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
    api_instance = pulsegrid_sdk.CrateApiProbeAgentsApi(api_client)
    body = None # object | Post probe agent result request

    try:
        api_response = api_instance.post_probe_agent_result(body)
        print("The response of CrateApiProbeAgentsApi->post_probe_agent_result:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling CrateApiProbeAgentsApi->post_probe_agent_result: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **body** | **object**| Post probe agent result request | 

### Return type

[**ProbeAgentResultCreated**](ProbeAgentResultCreated.md)

### Authorization

No authorization required

### HTTP request headers

 - **Content-Type**: application/json
 - **Accept**: application/json

### HTTP response details

| Status code | Description | Response headers |
|-------------|-------------|------------------|
**201** | Post probe agent result |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to Model list]](../README.md#documentation-for-models) [[Back to README]](../README.md)

# **probe_agent_heartbeat**
> ProbeAgentHeartbeatResponse probe_agent_heartbeat(body)

### Example


```python
import pulsegrid_sdk
from pulsegrid_sdk.models.probe_agent_heartbeat_response import ProbeAgentHeartbeatResponse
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
    api_instance = pulsegrid_sdk.CrateApiProbeAgentsApi(api_client)
    body = None # object | Probe agent heartbeat request

    try:
        api_response = api_instance.probe_agent_heartbeat(body)
        print("The response of CrateApiProbeAgentsApi->probe_agent_heartbeat:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling CrateApiProbeAgentsApi->probe_agent_heartbeat: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **body** | **object**| Probe agent heartbeat request | 

### Return type

[**ProbeAgentHeartbeatResponse**](ProbeAgentHeartbeatResponse.md)

### Authorization

No authorization required

### HTTP request headers

 - **Content-Type**: application/json
 - **Accept**: application/json

### HTTP response details

| Status code | Description | Response headers |
|-------------|-------------|------------------|
**201** | Probe agent heartbeat |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to Model list]](../README.md#documentation-for-models) [[Back to README]](../README.md)

# **rotate_probe_agent_signing_key**
> ProbeAgentRotateResponse rotate_probe_agent_signing_key(agent_id)

### Example

* Api Key Authentication (ApiKeyHeader):
* Bearer (JWT) Authentication (bearer_auth):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.probe_agent_rotate_response import ProbeAgentRotateResponse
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
    api_instance = pulsegrid_sdk.CrateApiProbeAgentsApi(api_client)
    agent_id = 56 # int | 

    try:
        api_response = api_instance.rotate_probe_agent_signing_key(agent_id)
        print("The response of CrateApiProbeAgentsApi->rotate_probe_agent_signing_key:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling CrateApiProbeAgentsApi->rotate_probe_agent_signing_key: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **agent_id** | **int**|  | 

### Return type

[**ProbeAgentRotateResponse**](ProbeAgentRotateResponse.md)

### Authorization

[ApiKeyHeader](../README.md#ApiKeyHeader), [bearer_auth](../README.md#bearer_auth)

### HTTP request headers

 - **Content-Type**: Not defined
 - **Accept**: application/json

### HTTP response details

| Status code | Description | Response headers |
|-------------|-------------|------------------|
**201** | Rotate probe agent signing key |  -  |
**401** | Unauthorized |  -  |
**404** | Resource not found |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to Model list]](../README.md#documentation-for-models) [[Back to README]](../README.md)

# **update_probe_agent**
> ProbeAgentRead update_probe_agent(agent_id, body)

### Example

* Api Key Authentication (ApiKeyHeader):
* Bearer (JWT) Authentication (bearer_auth):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.probe_agent_read import ProbeAgentRead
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
    api_instance = pulsegrid_sdk.CrateApiProbeAgentsApi(api_client)
    agent_id = 56 # int | 
    body = None # object | Update probe agent request

    try:
        api_response = api_instance.update_probe_agent(agent_id, body)
        print("The response of CrateApiProbeAgentsApi->update_probe_agent:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling CrateApiProbeAgentsApi->update_probe_agent: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **agent_id** | **int**|  | 
 **body** | **object**| Update probe agent request | 

### Return type

[**ProbeAgentRead**](ProbeAgentRead.md)

### Authorization

[ApiKeyHeader](../README.md#ApiKeyHeader), [bearer_auth](../README.md#bearer_auth)

### HTTP request headers

 - **Content-Type**: application/json
 - **Accept**: application/json

### HTTP response details

| Status code | Description | Response headers |
|-------------|-------------|------------------|
**200** | Update probe agent |  -  |
**401** | Unauthorized |  -  |
**404** | Resource not found |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to Model list]](../README.md#documentation-for-models) [[Back to README]](../README.md)

