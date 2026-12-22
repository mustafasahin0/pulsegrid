# pulsegrid_sdk.MonitorGroupsApi

All URIs are relative to *http://localhost*

Method | HTTP request | Description
------------- | ------------- | -------------
[**create_group_api_v1_monitor_groups_post**](MonitorGroupsApi.md#create_group_api_v1_monitor_groups_post) | **POST** /api/v1/monitor-groups | Create Group
[**delete_group_api_v1_monitor_groups_group_id_delete**](MonitorGroupsApi.md#delete_group_api_v1_monitor_groups_group_id_delete) | **DELETE** /api/v1/monitor-groups/{group_id} | Delete Group
[**get_group_api_v1_monitor_groups_group_id_get**](MonitorGroupsApi.md#get_group_api_v1_monitor_groups_group_id_get) | **GET** /api/v1/monitor-groups/{group_id} | Get Group
[**list_groups_api_v1_monitor_groups_get**](MonitorGroupsApi.md#list_groups_api_v1_monitor_groups_get) | **GET** /api/v1/monitor-groups | List Groups
[**update_group_api_v1_monitor_groups_group_id_patch**](MonitorGroupsApi.md#update_group_api_v1_monitor_groups_group_id_patch) | **PATCH** /api/v1/monitor-groups/{group_id} | Update Group


# **create_group_api_v1_monitor_groups_post**
> MonitorGroupRead create_group_api_v1_monitor_groups_post(monitor_group_create_request)

Create Group

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.monitor_group_create_request import MonitorGroupCreateRequest
from pulsegrid_sdk.models.monitor_group_read import MonitorGroupRead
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
    api_instance = pulsegrid_sdk.MonitorGroupsApi(api_client)
    monitor_group_create_request = pulsegrid_sdk.MonitorGroupCreateRequest() # MonitorGroupCreateRequest | 

    try:
        # Create Group
        api_response = api_instance.create_group_api_v1_monitor_groups_post(monitor_group_create_request)
        print("The response of MonitorGroupsApi->create_group_api_v1_monitor_groups_post:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling MonitorGroupsApi->create_group_api_v1_monitor_groups_post: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **monitor_group_create_request** | [**MonitorGroupCreateRequest**](MonitorGroupCreateRequest.md)|  | 

### Return type

[**MonitorGroupRead**](MonitorGroupRead.md)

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

# **delete_group_api_v1_monitor_groups_group_id_delete**
> delete_group_api_v1_monitor_groups_group_id_delete(group_id)

Delete Group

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
    api_instance = pulsegrid_sdk.MonitorGroupsApi(api_client)
    group_id = 56 # int | 

    try:
        # Delete Group
        api_instance.delete_group_api_v1_monitor_groups_group_id_delete(group_id)
    except Exception as e:
        print("Exception when calling MonitorGroupsApi->delete_group_api_v1_monitor_groups_group_id_delete: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **group_id** | **int**|  | 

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

# **get_group_api_v1_monitor_groups_group_id_get**
> MonitorGroupRead get_group_api_v1_monitor_groups_group_id_get(group_id)

Get Group

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.monitor_group_read import MonitorGroupRead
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
    api_instance = pulsegrid_sdk.MonitorGroupsApi(api_client)
    group_id = 56 # int | 

    try:
        # Get Group
        api_response = api_instance.get_group_api_v1_monitor_groups_group_id_get(group_id)
        print("The response of MonitorGroupsApi->get_group_api_v1_monitor_groups_group_id_get:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling MonitorGroupsApi->get_group_api_v1_monitor_groups_group_id_get: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **group_id** | **int**|  | 

### Return type

[**MonitorGroupRead**](MonitorGroupRead.md)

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

# **list_groups_api_v1_monitor_groups_get**
> List[MonitorGroupRead] list_groups_api_v1_monitor_groups_get()

List Groups

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.monitor_group_read import MonitorGroupRead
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
    api_instance = pulsegrid_sdk.MonitorGroupsApi(api_client)

    try:
        # List Groups
        api_response = api_instance.list_groups_api_v1_monitor_groups_get()
        print("The response of MonitorGroupsApi->list_groups_api_v1_monitor_groups_get:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling MonitorGroupsApi->list_groups_api_v1_monitor_groups_get: %s\n" % e)
```



### Parameters

This endpoint does not need any parameter.

### Return type

[**List[MonitorGroupRead]**](MonitorGroupRead.md)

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

# **update_group_api_v1_monitor_groups_group_id_patch**
> MonitorGroupRead update_group_api_v1_monitor_groups_group_id_patch(group_id, monitor_group_patch_request)

Update Group

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.monitor_group_patch_request import MonitorGroupPatchRequest
from pulsegrid_sdk.models.monitor_group_read import MonitorGroupRead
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
    api_instance = pulsegrid_sdk.MonitorGroupsApi(api_client)
    group_id = 56 # int | 
    monitor_group_patch_request = pulsegrid_sdk.MonitorGroupPatchRequest() # MonitorGroupPatchRequest | 

    try:
        # Update Group
        api_response = api_instance.update_group_api_v1_monitor_groups_group_id_patch(group_id, monitor_group_patch_request)
        print("The response of MonitorGroupsApi->update_group_api_v1_monitor_groups_group_id_patch:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling MonitorGroupsApi->update_group_api_v1_monitor_groups_group_id_patch: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **group_id** | **int**|  | 
 **monitor_group_patch_request** | [**MonitorGroupPatchRequest**](MonitorGroupPatchRequest.md)|  | 

### Return type

[**MonitorGroupRead**](MonitorGroupRead.md)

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

