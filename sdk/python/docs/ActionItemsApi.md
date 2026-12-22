# pulsegrid_sdk.ActionItemsApi

All URIs are relative to *http://localhost*

Method | HTTP request | Description
------------- | ------------- | -------------
[**action_item_summary_api_v1_action_items_summary_get**](ActionItemsApi.md#action_item_summary_api_v1_action_items_summary_get) | **GET** /api/v1/action-items/summary | Action Item Summary
[**create_action_item_api_v1_action_items_post**](ActionItemsApi.md#create_action_item_api_v1_action_items_post) | **POST** /api/v1/action-items | Create Action Item
[**delete_action_item_api_v1_action_items_item_id_delete**](ActionItemsApi.md#delete_action_item_api_v1_action_items_item_id_delete) | **DELETE** /api/v1/action-items/{item_id} | Delete Action Item
[**get_action_item_api_v1_action_items_item_id_get**](ActionItemsApi.md#get_action_item_api_v1_action_items_item_id_get) | **GET** /api/v1/action-items/{item_id} | Get Action Item
[**list_action_items_api_v1_action_items_get**](ActionItemsApi.md#list_action_items_api_v1_action_items_get) | **GET** /api/v1/action-items | List Action Items
[**list_incident_action_items_api_v1_incidents_incident_id_action_items_get**](ActionItemsApi.md#list_incident_action_items_api_v1_incidents_incident_id_action_items_get) | **GET** /api/v1/incidents/{incident_id}/action-items | List Incident Action Items
[**patch_action_item_api_v1_action_items_item_id_patch**](ActionItemsApi.md#patch_action_item_api_v1_action_items_item_id_patch) | **PATCH** /api/v1/action-items/{item_id} | Patch Action Item


# **action_item_summary_api_v1_action_items_summary_get**
> ActionItemSummary action_item_summary_api_v1_action_items_summary_get()

Action Item Summary

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.action_item_summary import ActionItemSummary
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
    api_instance = pulsegrid_sdk.ActionItemsApi(api_client)

    try:
        # Action Item Summary
        api_response = api_instance.action_item_summary_api_v1_action_items_summary_get()
        print("The response of ActionItemsApi->action_item_summary_api_v1_action_items_summary_get:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling ActionItemsApi->action_item_summary_api_v1_action_items_summary_get: %s\n" % e)
```



### Parameters

This endpoint does not need any parameter.

### Return type

[**ActionItemSummary**](ActionItemSummary.md)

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

# **create_action_item_api_v1_action_items_post**
> ActionItemRead create_action_item_api_v1_action_items_post(action_item_create_request)

Create Action Item

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.action_item_create_request import ActionItemCreateRequest
from pulsegrid_sdk.models.action_item_read import ActionItemRead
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
    api_instance = pulsegrid_sdk.ActionItemsApi(api_client)
    action_item_create_request = pulsegrid_sdk.ActionItemCreateRequest() # ActionItemCreateRequest | 

    try:
        # Create Action Item
        api_response = api_instance.create_action_item_api_v1_action_items_post(action_item_create_request)
        print("The response of ActionItemsApi->create_action_item_api_v1_action_items_post:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling ActionItemsApi->create_action_item_api_v1_action_items_post: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **action_item_create_request** | [**ActionItemCreateRequest**](ActionItemCreateRequest.md)|  | 

### Return type

[**ActionItemRead**](ActionItemRead.md)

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

# **delete_action_item_api_v1_action_items_item_id_delete**
> delete_action_item_api_v1_action_items_item_id_delete(item_id)

Delete Action Item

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
    api_instance = pulsegrid_sdk.ActionItemsApi(api_client)
    item_id = 56 # int | 

    try:
        # Delete Action Item
        api_instance.delete_action_item_api_v1_action_items_item_id_delete(item_id)
    except Exception as e:
        print("Exception when calling ActionItemsApi->delete_action_item_api_v1_action_items_item_id_delete: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **item_id** | **int**|  | 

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

# **get_action_item_api_v1_action_items_item_id_get**
> ActionItemRead get_action_item_api_v1_action_items_item_id_get(item_id)

Get Action Item

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.action_item_read import ActionItemRead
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
    api_instance = pulsegrid_sdk.ActionItemsApi(api_client)
    item_id = 56 # int | 

    try:
        # Get Action Item
        api_response = api_instance.get_action_item_api_v1_action_items_item_id_get(item_id)
        print("The response of ActionItemsApi->get_action_item_api_v1_action_items_item_id_get:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling ActionItemsApi->get_action_item_api_v1_action_items_item_id_get: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **item_id** | **int**|  | 

### Return type

[**ActionItemRead**](ActionItemRead.md)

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

# **list_action_items_api_v1_action_items_get**
> List[ActionItemRead] list_action_items_api_v1_action_items_get(status=status, owner=owner, overdue=overdue)

List Action Items

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.action_item_read import ActionItemRead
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
    api_instance = pulsegrid_sdk.ActionItemsApi(api_client)
    status = 'status_example' # str |  (optional)
    owner = 56 # int |  (optional)
    overdue = True # bool |  (optional)

    try:
        # List Action Items
        api_response = api_instance.list_action_items_api_v1_action_items_get(status=status, owner=owner, overdue=overdue)
        print("The response of ActionItemsApi->list_action_items_api_v1_action_items_get:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling ActionItemsApi->list_action_items_api_v1_action_items_get: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **status** | **str**|  | [optional] 
 **owner** | **int**|  | [optional] 
 **overdue** | **bool**|  | [optional] 

### Return type

[**List[ActionItemRead]**](ActionItemRead.md)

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

# **list_incident_action_items_api_v1_incidents_incident_id_action_items_get**
> List[ActionItemRead] list_incident_action_items_api_v1_incidents_incident_id_action_items_get(incident_id)

List Incident Action Items

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.action_item_read import ActionItemRead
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
    api_instance = pulsegrid_sdk.ActionItemsApi(api_client)
    incident_id = 56 # int | 

    try:
        # List Incident Action Items
        api_response = api_instance.list_incident_action_items_api_v1_incidents_incident_id_action_items_get(incident_id)
        print("The response of ActionItemsApi->list_incident_action_items_api_v1_incidents_incident_id_action_items_get:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling ActionItemsApi->list_incident_action_items_api_v1_incidents_incident_id_action_items_get: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **incident_id** | **int**|  | 

### Return type

[**List[ActionItemRead]**](ActionItemRead.md)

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

# **patch_action_item_api_v1_action_items_item_id_patch**
> ActionItemRead patch_action_item_api_v1_action_items_item_id_patch(item_id, action_item_patch_request)

Patch Action Item

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.action_item_patch_request import ActionItemPatchRequest
from pulsegrid_sdk.models.action_item_read import ActionItemRead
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
    api_instance = pulsegrid_sdk.ActionItemsApi(api_client)
    item_id = 56 # int | 
    action_item_patch_request = pulsegrid_sdk.ActionItemPatchRequest() # ActionItemPatchRequest | 

    try:
        # Patch Action Item
        api_response = api_instance.patch_action_item_api_v1_action_items_item_id_patch(item_id, action_item_patch_request)
        print("The response of ActionItemsApi->patch_action_item_api_v1_action_items_item_id_patch:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling ActionItemsApi->patch_action_item_api_v1_action_items_item_id_patch: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **item_id** | **int**|  | 
 **action_item_patch_request** | [**ActionItemPatchRequest**](ActionItemPatchRequest.md)|  | 

### Return type

[**ActionItemRead**](ActionItemRead.md)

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

