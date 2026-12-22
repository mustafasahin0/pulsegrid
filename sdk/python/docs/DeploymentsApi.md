# pulsegrid_sdk.DeploymentsApi

All URIs are relative to *http://localhost*

Method | HTTP request | Description
------------- | ------------- | -------------
[**correlate_deployments_api_v1_deployments_correlate_incident_id_get**](DeploymentsApi.md#correlate_deployments_api_v1_deployments_correlate_incident_id_get) | **GET** /api/v1/deployments/correlate/{incident_id} | Correlate Deployments
[**create_deployment_api_v1_deployments_post**](DeploymentsApi.md#create_deployment_api_v1_deployments_post) | **POST** /api/v1/deployments | Create Deployment
[**delete_deployment_api_v1_deployments_deployment_id_delete**](DeploymentsApi.md#delete_deployment_api_v1_deployments_deployment_id_delete) | **DELETE** /api/v1/deployments/{deployment_id} | Delete Deployment
[**get_deployment_api_v1_deployments_deployment_id_get**](DeploymentsApi.md#get_deployment_api_v1_deployments_deployment_id_get) | **GET** /api/v1/deployments/{deployment_id} | Get Deployment
[**list_deployments_api_v1_deployments_get**](DeploymentsApi.md#list_deployments_api_v1_deployments_get) | **GET** /api/v1/deployments | List Deployments
[**update_deployment_api_v1_deployments_deployment_id_patch**](DeploymentsApi.md#update_deployment_api_v1_deployments_deployment_id_patch) | **PATCH** /api/v1/deployments/{deployment_id} | Update Deployment


# **correlate_deployments_api_v1_deployments_correlate_incident_id_get**
> DeploymentCorrelateResponse correlate_deployments_api_v1_deployments_correlate_incident_id_get(incident_id, window_minutes=window_minutes)

Correlate Deployments

Deployments that landed within the window before an incident.

NOTE: declared before ``/{deployment_id}`` so FastAPI matches the
literal ``correlate`` segment first (an int path converter would
otherwise swallow it and 422).

The window is ``[incident.started_at - window_minutes,
incident.started_at]`` — deployments after the incident started are
not "before" it. When the incident's monitor is linked to catalog
services, results narrow to those services' deployments plus
org-wide (service-less) ones; an incident without a monitor (e.g.
heartbeat) sees the whole org's window.

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.deployment_correlate_response import DeploymentCorrelateResponse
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
    api_instance = pulsegrid_sdk.DeploymentsApi(api_client)
    incident_id = 56 # int | 
    window_minutes = 60 # int |  (optional) (default to 60)

    try:
        # Correlate Deployments
        api_response = api_instance.correlate_deployments_api_v1_deployments_correlate_incident_id_get(incident_id, window_minutes=window_minutes)
        print("The response of DeploymentsApi->correlate_deployments_api_v1_deployments_correlate_incident_id_get:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling DeploymentsApi->correlate_deployments_api_v1_deployments_correlate_incident_id_get: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **incident_id** | **int**|  | 
 **window_minutes** | **int**|  | [optional] [default to 60]

### Return type

[**DeploymentCorrelateResponse**](DeploymentCorrelateResponse.md)

### Authorization

[APIKeyHeader](../README.md#APIKeyHeader), [OAuth2PasswordBearer](../README.md#OAuth2PasswordBearer)

### HTTP request headers

 - **Content-Type**: Not defined
 - **Accept**: application/json

### HTTP response details

| Status code | Description | Response headers |
|-------------|-------------|------------------|
**200** | Successful Response |  -  |
**422** | Validation Error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to Model list]](../README.md#documentation-for-models) [[Back to README]](../README.md)

# **create_deployment_api_v1_deployments_post**
> DeploymentRead create_deployment_api_v1_deployments_post(deployment_create_request)

Create Deployment

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.deployment_create_request import DeploymentCreateRequest
from pulsegrid_sdk.models.deployment_read import DeploymentRead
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
    api_instance = pulsegrid_sdk.DeploymentsApi(api_client)
    deployment_create_request = pulsegrid_sdk.DeploymentCreateRequest() # DeploymentCreateRequest | 

    try:
        # Create Deployment
        api_response = api_instance.create_deployment_api_v1_deployments_post(deployment_create_request)
        print("The response of DeploymentsApi->create_deployment_api_v1_deployments_post:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling DeploymentsApi->create_deployment_api_v1_deployments_post: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **deployment_create_request** | [**DeploymentCreateRequest**](DeploymentCreateRequest.md)|  | 

### Return type

[**DeploymentRead**](DeploymentRead.md)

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

# **delete_deployment_api_v1_deployments_deployment_id_delete**
> delete_deployment_api_v1_deployments_deployment_id_delete(deployment_id)

Delete Deployment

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
    api_instance = pulsegrid_sdk.DeploymentsApi(api_client)
    deployment_id = 56 # int | 

    try:
        # Delete Deployment
        api_instance.delete_deployment_api_v1_deployments_deployment_id_delete(deployment_id)
    except Exception as e:
        print("Exception when calling DeploymentsApi->delete_deployment_api_v1_deployments_deployment_id_delete: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **deployment_id** | **int**|  | 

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

# **get_deployment_api_v1_deployments_deployment_id_get**
> DeploymentRead get_deployment_api_v1_deployments_deployment_id_get(deployment_id)

Get Deployment

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.deployment_read import DeploymentRead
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
    api_instance = pulsegrid_sdk.DeploymentsApi(api_client)
    deployment_id = 56 # int | 

    try:
        # Get Deployment
        api_response = api_instance.get_deployment_api_v1_deployments_deployment_id_get(deployment_id)
        print("The response of DeploymentsApi->get_deployment_api_v1_deployments_deployment_id_get:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling DeploymentsApi->get_deployment_api_v1_deployments_deployment_id_get: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **deployment_id** | **int**|  | 

### Return type

[**DeploymentRead**](DeploymentRead.md)

### Authorization

[APIKeyHeader](../README.md#APIKeyHeader), [OAuth2PasswordBearer](../README.md#OAuth2PasswordBearer)

### HTTP request headers

 - **Content-Type**: Not defined
 - **Accept**: application/json

### HTTP response details

| Status code | Description | Response headers |
|-------------|-------------|------------------|
**200** | Successful Response |  -  |
**422** | Validation Error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to Model list]](../README.md#documentation-for-models) [[Back to README]](../README.md)

# **list_deployments_api_v1_deployments_get**
> List[DeploymentRead] list_deployments_api_v1_deployments_get(environment=environment, service_id=service_id)

List Deployments

The deployment timeline — newest first, filterable by environment
and service.

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.deployment_read import DeploymentRead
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
    api_instance = pulsegrid_sdk.DeploymentsApi(api_client)
    environment = 'environment_example' # str |  (optional)
    service_id = 56 # int |  (optional)

    try:
        # List Deployments
        api_response = api_instance.list_deployments_api_v1_deployments_get(environment=environment, service_id=service_id)
        print("The response of DeploymentsApi->list_deployments_api_v1_deployments_get:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling DeploymentsApi->list_deployments_api_v1_deployments_get: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **environment** | **str**|  | [optional] 
 **service_id** | **int**|  | [optional] 

### Return type

[**List[DeploymentRead]**](DeploymentRead.md)

### Authorization

[APIKeyHeader](../README.md#APIKeyHeader), [OAuth2PasswordBearer](../README.md#OAuth2PasswordBearer)

### HTTP request headers

 - **Content-Type**: Not defined
 - **Accept**: application/json

### HTTP response details

| Status code | Description | Response headers |
|-------------|-------------|------------------|
**200** | Successful Response |  -  |
**422** | Validation Error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to Model list]](../README.md#documentation-for-models) [[Back to README]](../README.md)

# **update_deployment_api_v1_deployments_deployment_id_patch**
> DeploymentRead update_deployment_api_v1_deployments_deployment_id_patch(deployment_id, deployment_patch_request)

Update Deployment

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.deployment_patch_request import DeploymentPatchRequest
from pulsegrid_sdk.models.deployment_read import DeploymentRead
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
    api_instance = pulsegrid_sdk.DeploymentsApi(api_client)
    deployment_id = 56 # int | 
    deployment_patch_request = pulsegrid_sdk.DeploymentPatchRequest() # DeploymentPatchRequest | 

    try:
        # Update Deployment
        api_response = api_instance.update_deployment_api_v1_deployments_deployment_id_patch(deployment_id, deployment_patch_request)
        print("The response of DeploymentsApi->update_deployment_api_v1_deployments_deployment_id_patch:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling DeploymentsApi->update_deployment_api_v1_deployments_deployment_id_patch: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **deployment_id** | **int**|  | 
 **deployment_patch_request** | [**DeploymentPatchRequest**](DeploymentPatchRequest.md)|  | 

### Return type

[**DeploymentRead**](DeploymentRead.md)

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

