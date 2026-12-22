# pulsegrid_sdk.RemediationApi

All URIs are relative to *http://localhost*

Method | HTTP request | Description
------------- | ------------- | -------------
[**create_action_api_v1_remediation_actions_post**](RemediationApi.md#create_action_api_v1_remediation_actions_post) | **POST** /api/v1/remediation-actions | Create Action
[**delete_action_api_v1_remediation_actions_action_id_delete**](RemediationApi.md#delete_action_api_v1_remediation_actions_action_id_delete) | **DELETE** /api/v1/remediation-actions/{action_id} | Delete Action
[**get_action_api_v1_remediation_actions_action_id_get**](RemediationApi.md#get_action_api_v1_remediation_actions_action_id_get) | **GET** /api/v1/remediation-actions/{action_id} | Get Action
[**list_actions_api_v1_remediation_actions_get**](RemediationApi.md#list_actions_api_v1_remediation_actions_get) | **GET** /api/v1/remediation-actions | List Actions
[**list_runs_api_v1_remediation_actions_action_id_runs_get**](RemediationApi.md#list_runs_api_v1_remediation_actions_action_id_runs_get) | **GET** /api/v1/remediation-actions/{action_id}/runs | List Runs
[**test_action_api_v1_remediation_actions_action_id_test_post**](RemediationApi.md#test_action_api_v1_remediation_actions_action_id_test_post) | **POST** /api/v1/remediation-actions/{action_id}/test | Test Action
[**update_action_api_v1_remediation_actions_action_id_patch**](RemediationApi.md#update_action_api_v1_remediation_actions_action_id_patch) | **PATCH** /api/v1/remediation-actions/{action_id} | Update Action


# **create_action_api_v1_remediation_actions_post**
> RemediationActionRead create_action_api_v1_remediation_actions_post(remediation_action_create_request)

Create Action

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.remediation_action_create_request import RemediationActionCreateRequest
from pulsegrid_sdk.models.remediation_action_read import RemediationActionRead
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
    api_instance = pulsegrid_sdk.RemediationApi(api_client)
    remediation_action_create_request = pulsegrid_sdk.RemediationActionCreateRequest() # RemediationActionCreateRequest | 

    try:
        # Create Action
        api_response = api_instance.create_action_api_v1_remediation_actions_post(remediation_action_create_request)
        print("The response of RemediationApi->create_action_api_v1_remediation_actions_post:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling RemediationApi->create_action_api_v1_remediation_actions_post: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **remediation_action_create_request** | [**RemediationActionCreateRequest**](RemediationActionCreateRequest.md)|  | 

### Return type

[**RemediationActionRead**](RemediationActionRead.md)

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

# **delete_action_api_v1_remediation_actions_action_id_delete**
> delete_action_api_v1_remediation_actions_action_id_delete(action_id)

Delete Action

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
    api_instance = pulsegrid_sdk.RemediationApi(api_client)
    action_id = 56 # int | 

    try:
        # Delete Action
        api_instance.delete_action_api_v1_remediation_actions_action_id_delete(action_id)
    except Exception as e:
        print("Exception when calling RemediationApi->delete_action_api_v1_remediation_actions_action_id_delete: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **action_id** | **int**|  | 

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

# **get_action_api_v1_remediation_actions_action_id_get**
> RemediationActionRead get_action_api_v1_remediation_actions_action_id_get(action_id)

Get Action

Member-facing read — headers (#70) and url (#234) masked for
non-writers (API keys of either scope included).

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.remediation_action_read import RemediationActionRead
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
    api_instance = pulsegrid_sdk.RemediationApi(api_client)
    action_id = 56 # int | 

    try:
        # Get Action
        api_response = api_instance.get_action_api_v1_remediation_actions_action_id_get(action_id)
        print("The response of RemediationApi->get_action_api_v1_remediation_actions_action_id_get:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling RemediationApi->get_action_api_v1_remediation_actions_action_id_get: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **action_id** | **int**|  | 

### Return type

[**RemediationActionRead**](RemediationActionRead.md)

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

# **list_actions_api_v1_remediation_actions_get**
> List[RemediationActionRead] list_actions_api_v1_remediation_actions_get()

List Actions

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.remediation_action_read import RemediationActionRead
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
    api_instance = pulsegrid_sdk.RemediationApi(api_client)

    try:
        # List Actions
        api_response = api_instance.list_actions_api_v1_remediation_actions_get()
        print("The response of RemediationApi->list_actions_api_v1_remediation_actions_get:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling RemediationApi->list_actions_api_v1_remediation_actions_get: %s\n" % e)
```



### Parameters

This endpoint does not need any parameter.

### Return type

[**List[RemediationActionRead]**](RemediationActionRead.md)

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

# **list_runs_api_v1_remediation_actions_action_id_runs_get**
> List[RemediationRunRead] list_runs_api_v1_remediation_actions_action_id_runs_get(action_id, limit=limit)

List Runs

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.remediation_run_read import RemediationRunRead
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
    api_instance = pulsegrid_sdk.RemediationApi(api_client)
    action_id = 56 # int | 
    limit = 50 # int |  (optional) (default to 50)

    try:
        # List Runs
        api_response = api_instance.list_runs_api_v1_remediation_actions_action_id_runs_get(action_id, limit=limit)
        print("The response of RemediationApi->list_runs_api_v1_remediation_actions_action_id_runs_get:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling RemediationApi->list_runs_api_v1_remediation_actions_action_id_runs_get: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **action_id** | **int**|  | 
 **limit** | **int**|  | [optional] [default to 50]

### Return type

[**List[RemediationRunRead]**](RemediationRunRead.md)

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

# **test_action_api_v1_remediation_actions_action_id_test_post**
> RemediationTestResult test_action_api_v1_remediation_actions_action_id_test_post(action_id)

Test Action

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.remediation_test_result import RemediationTestResult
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
    api_instance = pulsegrid_sdk.RemediationApi(api_client)
    action_id = 56 # int | 

    try:
        # Test Action
        api_response = api_instance.test_action_api_v1_remediation_actions_action_id_test_post(action_id)
        print("The response of RemediationApi->test_action_api_v1_remediation_actions_action_id_test_post:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling RemediationApi->test_action_api_v1_remediation_actions_action_id_test_post: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **action_id** | **int**|  | 

### Return type

[**RemediationTestResult**](RemediationTestResult.md)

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

# **update_action_api_v1_remediation_actions_action_id_patch**
> RemediationActionRead update_action_api_v1_remediation_actions_action_id_patch(action_id, remediation_action_patch_request)

Update Action

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.remediation_action_patch_request import RemediationActionPatchRequest
from pulsegrid_sdk.models.remediation_action_read import RemediationActionRead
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
    api_instance = pulsegrid_sdk.RemediationApi(api_client)
    action_id = 56 # int | 
    remediation_action_patch_request = pulsegrid_sdk.RemediationActionPatchRequest() # RemediationActionPatchRequest | 

    try:
        # Update Action
        api_response = api_instance.update_action_api_v1_remediation_actions_action_id_patch(action_id, remediation_action_patch_request)
        print("The response of RemediationApi->update_action_api_v1_remediation_actions_action_id_patch:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling RemediationApi->update_action_api_v1_remediation_actions_action_id_patch: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **action_id** | **int**|  | 
 **remediation_action_patch_request** | [**RemediationActionPatchRequest**](RemediationActionPatchRequest.md)|  | 

### Return type

[**RemediationActionRead**](RemediationActionRead.md)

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

