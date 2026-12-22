# pulsegrid_sdk.OncallApi

All URIs are relative to *http://localhost*

Method | HTTP request | Description
------------- | ------------- | -------------
[**create_override_api_v1_oncall_schedules_schedule_id_overrides_post**](OncallApi.md#create_override_api_v1_oncall_schedules_schedule_id_overrides_post) | **POST** /api/v1/oncall-schedules/{schedule_id}/overrides | Create Override
[**create_schedule_api_v1_oncall_schedules_post**](OncallApi.md#create_schedule_api_v1_oncall_schedules_post) | **POST** /api/v1/oncall-schedules | Create Schedule
[**delete_override_api_v1_oncall_schedules_schedule_id_overrides_override_id_delete**](OncallApi.md#delete_override_api_v1_oncall_schedules_schedule_id_overrides_override_id_delete) | **DELETE** /api/v1/oncall-schedules/{schedule_id}/overrides/{override_id} | Delete Override
[**delete_schedule_api_v1_oncall_schedules_schedule_id_delete**](OncallApi.md#delete_schedule_api_v1_oncall_schedules_schedule_id_delete) | **DELETE** /api/v1/oncall-schedules/{schedule_id} | Delete Schedule
[**get_current_api_v1_oncall_schedules_schedule_id_current_get**](OncallApi.md#get_current_api_v1_oncall_schedules_schedule_id_current_get) | **GET** /api/v1/oncall-schedules/{schedule_id}/current | Get Current
[**list_overrides_api_v1_oncall_schedules_schedule_id_overrides_get**](OncallApi.md#list_overrides_api_v1_oncall_schedules_schedule_id_overrides_get) | **GET** /api/v1/oncall-schedules/{schedule_id}/overrides | List Overrides
[**list_schedules_api_v1_oncall_schedules_get**](OncallApi.md#list_schedules_api_v1_oncall_schedules_get) | **GET** /api/v1/oncall-schedules | List Schedules
[**update_schedule_api_v1_oncall_schedules_schedule_id_patch**](OncallApi.md#update_schedule_api_v1_oncall_schedules_schedule_id_patch) | **PATCH** /api/v1/oncall-schedules/{schedule_id} | Update Schedule


# **create_override_api_v1_oncall_schedules_schedule_id_overrides_post**
> OnCallOverrideRead create_override_api_v1_oncall_schedules_schedule_id_overrides_post(schedule_id, on_call_override_create_request)

Create Override

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.on_call_override_create_request import OnCallOverrideCreateRequest
from pulsegrid_sdk.models.on_call_override_read import OnCallOverrideRead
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
    api_instance = pulsegrid_sdk.OncallApi(api_client)
    schedule_id = 56 # int | 
    on_call_override_create_request = pulsegrid_sdk.OnCallOverrideCreateRequest() # OnCallOverrideCreateRequest | 

    try:
        # Create Override
        api_response = api_instance.create_override_api_v1_oncall_schedules_schedule_id_overrides_post(schedule_id, on_call_override_create_request)
        print("The response of OncallApi->create_override_api_v1_oncall_schedules_schedule_id_overrides_post:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling OncallApi->create_override_api_v1_oncall_schedules_schedule_id_overrides_post: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **schedule_id** | **int**|  | 
 **on_call_override_create_request** | [**OnCallOverrideCreateRequest**](OnCallOverrideCreateRequest.md)|  | 

### Return type

[**OnCallOverrideRead**](OnCallOverrideRead.md)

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

# **create_schedule_api_v1_oncall_schedules_post**
> OnCallScheduleRead create_schedule_api_v1_oncall_schedules_post(on_call_schedule_create_request)

Create Schedule

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.on_call_schedule_create_request import OnCallScheduleCreateRequest
from pulsegrid_sdk.models.on_call_schedule_read import OnCallScheduleRead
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
    api_instance = pulsegrid_sdk.OncallApi(api_client)
    on_call_schedule_create_request = pulsegrid_sdk.OnCallScheduleCreateRequest() # OnCallScheduleCreateRequest | 

    try:
        # Create Schedule
        api_response = api_instance.create_schedule_api_v1_oncall_schedules_post(on_call_schedule_create_request)
        print("The response of OncallApi->create_schedule_api_v1_oncall_schedules_post:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling OncallApi->create_schedule_api_v1_oncall_schedules_post: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **on_call_schedule_create_request** | [**OnCallScheduleCreateRequest**](OnCallScheduleCreateRequest.md)|  | 

### Return type

[**OnCallScheduleRead**](OnCallScheduleRead.md)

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

# **delete_override_api_v1_oncall_schedules_schedule_id_overrides_override_id_delete**
> delete_override_api_v1_oncall_schedules_schedule_id_overrides_override_id_delete(schedule_id, override_id)

Delete Override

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
    api_instance = pulsegrid_sdk.OncallApi(api_client)
    schedule_id = 56 # int | 
    override_id = 56 # int | 

    try:
        # Delete Override
        api_instance.delete_override_api_v1_oncall_schedules_schedule_id_overrides_override_id_delete(schedule_id, override_id)
    except Exception as e:
        print("Exception when calling OncallApi->delete_override_api_v1_oncall_schedules_schedule_id_overrides_override_id_delete: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **schedule_id** | **int**|  | 
 **override_id** | **int**|  | 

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

# **delete_schedule_api_v1_oncall_schedules_schedule_id_delete**
> delete_schedule_api_v1_oncall_schedules_schedule_id_delete(schedule_id)

Delete Schedule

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
    api_instance = pulsegrid_sdk.OncallApi(api_client)
    schedule_id = 56 # int | 

    try:
        # Delete Schedule
        api_instance.delete_schedule_api_v1_oncall_schedules_schedule_id_delete(schedule_id)
    except Exception as e:
        print("Exception when calling OncallApi->delete_schedule_api_v1_oncall_schedules_schedule_id_delete: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **schedule_id** | **int**|  | 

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

# **get_current_api_v1_oncall_schedules_schedule_id_current_get**
> OnCallCurrent get_current_api_v1_oncall_schedules_schedule_id_current_get(schedule_id)

Get Current

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.on_call_current import OnCallCurrent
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
    api_instance = pulsegrid_sdk.OncallApi(api_client)
    schedule_id = 56 # int | 

    try:
        # Get Current
        api_response = api_instance.get_current_api_v1_oncall_schedules_schedule_id_current_get(schedule_id)
        print("The response of OncallApi->get_current_api_v1_oncall_schedules_schedule_id_current_get:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling OncallApi->get_current_api_v1_oncall_schedules_schedule_id_current_get: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **schedule_id** | **int**|  | 

### Return type

[**OnCallCurrent**](OnCallCurrent.md)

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

# **list_overrides_api_v1_oncall_schedules_schedule_id_overrides_get**
> List[OnCallOverrideRead] list_overrides_api_v1_oncall_schedules_schedule_id_overrides_get(schedule_id)

List Overrides

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.on_call_override_read import OnCallOverrideRead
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
    api_instance = pulsegrid_sdk.OncallApi(api_client)
    schedule_id = 56 # int | 

    try:
        # List Overrides
        api_response = api_instance.list_overrides_api_v1_oncall_schedules_schedule_id_overrides_get(schedule_id)
        print("The response of OncallApi->list_overrides_api_v1_oncall_schedules_schedule_id_overrides_get:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling OncallApi->list_overrides_api_v1_oncall_schedules_schedule_id_overrides_get: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **schedule_id** | **int**|  | 

### Return type

[**List[OnCallOverrideRead]**](OnCallOverrideRead.md)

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

# **list_schedules_api_v1_oncall_schedules_get**
> List[OnCallScheduleRead] list_schedules_api_v1_oncall_schedules_get()

List Schedules

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.on_call_schedule_read import OnCallScheduleRead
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
    api_instance = pulsegrid_sdk.OncallApi(api_client)

    try:
        # List Schedules
        api_response = api_instance.list_schedules_api_v1_oncall_schedules_get()
        print("The response of OncallApi->list_schedules_api_v1_oncall_schedules_get:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling OncallApi->list_schedules_api_v1_oncall_schedules_get: %s\n" % e)
```



### Parameters

This endpoint does not need any parameter.

### Return type

[**List[OnCallScheduleRead]**](OnCallScheduleRead.md)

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

# **update_schedule_api_v1_oncall_schedules_schedule_id_patch**
> OnCallScheduleRead update_schedule_api_v1_oncall_schedules_schedule_id_patch(schedule_id, on_call_schedule_patch_request)

Update Schedule

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.on_call_schedule_patch_request import OnCallSchedulePatchRequest
from pulsegrid_sdk.models.on_call_schedule_read import OnCallScheduleRead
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
    api_instance = pulsegrid_sdk.OncallApi(api_client)
    schedule_id = 56 # int | 
    on_call_schedule_patch_request = pulsegrid_sdk.OnCallSchedulePatchRequest() # OnCallSchedulePatchRequest | 

    try:
        # Update Schedule
        api_response = api_instance.update_schedule_api_v1_oncall_schedules_schedule_id_patch(schedule_id, on_call_schedule_patch_request)
        print("The response of OncallApi->update_schedule_api_v1_oncall_schedules_schedule_id_patch:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling OncallApi->update_schedule_api_v1_oncall_schedules_schedule_id_patch: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **schedule_id** | **int**|  | 
 **on_call_schedule_patch_request** | [**OnCallSchedulePatchRequest**](OnCallSchedulePatchRequest.md)|  | 

### Return type

[**OnCallScheduleRead**](OnCallScheduleRead.md)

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

