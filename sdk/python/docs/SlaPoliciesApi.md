# pulsegrid_sdk.SlaPoliciesApi

All URIs are relative to *http://localhost*

Method | HTTP request | Description
------------- | ------------- | -------------
[**create_sla_policy_api_v1_sla_policies_post**](SlaPoliciesApi.md#create_sla_policy_api_v1_sla_policies_post) | **POST** /api/v1/sla-policies | Create Sla Policy
[**delete_sla_policy_api_v1_sla_policies_policy_id_delete**](SlaPoliciesApi.md#delete_sla_policy_api_v1_sla_policies_policy_id_delete) | **DELETE** /api/v1/sla-policies/{policy_id} | Delete Sla Policy
[**get_sla_policy_api_v1_sla_policies_policy_id_get**](SlaPoliciesApi.md#get_sla_policy_api_v1_sla_policies_policy_id_get) | **GET** /api/v1/sla-policies/{policy_id} | Get Sla Policy
[**list_sla_policies_api_v1_sla_policies_get**](SlaPoliciesApi.md#list_sla_policies_api_v1_sla_policies_get) | **GET** /api/v1/sla-policies | List Sla Policies
[**patch_sla_policy_api_v1_sla_policies_policy_id_patch**](SlaPoliciesApi.md#patch_sla_policy_api_v1_sla_policies_policy_id_patch) | **PATCH** /api/v1/sla-policies/{policy_id} | Patch Sla Policy


# **create_sla_policy_api_v1_sla_policies_post**
> SlaPolicyRead create_sla_policy_api_v1_sla_policies_post(sla_policy_create_request)

Create Sla Policy

Create one severity's policy (409 if the org already has one).

Concurrent duplicate creates are race-safe (#154): the probe below is
check-then-act, so the INSERT runs inside a SAVEPOINT (mirroring #153's
link fix) and collides on ``uq_sla_policies_pair`` (migration 0061) — the
loser rolls back only its own insert, re-reads the pair, and returns the
same 409 a sequential second create gets.

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.sla_policy_create_request import SlaPolicyCreateRequest
from pulsegrid_sdk.models.sla_policy_read import SlaPolicyRead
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
    api_instance = pulsegrid_sdk.SlaPoliciesApi(api_client)
    sla_policy_create_request = pulsegrid_sdk.SlaPolicyCreateRequest() # SlaPolicyCreateRequest | 

    try:
        # Create Sla Policy
        api_response = api_instance.create_sla_policy_api_v1_sla_policies_post(sla_policy_create_request)
        print("The response of SlaPoliciesApi->create_sla_policy_api_v1_sla_policies_post:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling SlaPoliciesApi->create_sla_policy_api_v1_sla_policies_post: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **sla_policy_create_request** | [**SlaPolicyCreateRequest**](SlaPolicyCreateRequest.md)|  | 

### Return type

[**SlaPolicyRead**](SlaPolicyRead.md)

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

# **delete_sla_policy_api_v1_sla_policies_policy_id_delete**
> delete_sla_policy_api_v1_sla_policies_policy_id_delete(policy_id)

Delete Sla Policy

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
    api_instance = pulsegrid_sdk.SlaPoliciesApi(api_client)
    policy_id = 56 # int | 

    try:
        # Delete Sla Policy
        api_instance.delete_sla_policy_api_v1_sla_policies_policy_id_delete(policy_id)
    except Exception as e:
        print("Exception when calling SlaPoliciesApi->delete_sla_policy_api_v1_sla_policies_policy_id_delete: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **policy_id** | **int**|  | 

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

# **get_sla_policy_api_v1_sla_policies_policy_id_get**
> SlaPolicyRead get_sla_policy_api_v1_sla_policies_policy_id_get(policy_id)

Get Sla Policy

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.sla_policy_read import SlaPolicyRead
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
    api_instance = pulsegrid_sdk.SlaPoliciesApi(api_client)
    policy_id = 56 # int | 

    try:
        # Get Sla Policy
        api_response = api_instance.get_sla_policy_api_v1_sla_policies_policy_id_get(policy_id)
        print("The response of SlaPoliciesApi->get_sla_policy_api_v1_sla_policies_policy_id_get:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling SlaPoliciesApi->get_sla_policy_api_v1_sla_policies_policy_id_get: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **policy_id** | **int**|  | 

### Return type

[**SlaPolicyRead**](SlaPolicyRead.md)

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

# **list_sla_policies_api_v1_sla_policies_get**
> List[SlaPolicyRead] list_sla_policies_api_v1_sla_policies_get()

List Sla Policies

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.sla_policy_read import SlaPolicyRead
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
    api_instance = pulsegrid_sdk.SlaPoliciesApi(api_client)

    try:
        # List Sla Policies
        api_response = api_instance.list_sla_policies_api_v1_sla_policies_get()
        print("The response of SlaPoliciesApi->list_sla_policies_api_v1_sla_policies_get:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling SlaPoliciesApi->list_sla_policies_api_v1_sla_policies_get: %s\n" % e)
```



### Parameters

This endpoint does not need any parameter.

### Return type

[**List[SlaPolicyRead]**](SlaPolicyRead.md)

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

# **patch_sla_policy_api_v1_sla_policies_policy_id_patch**
> SlaPolicyRead patch_sla_policy_api_v1_sla_policies_policy_id_patch(policy_id, sla_policy_patch_request)

Patch Sla Policy

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.sla_policy_patch_request import SlaPolicyPatchRequest
from pulsegrid_sdk.models.sla_policy_read import SlaPolicyRead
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
    api_instance = pulsegrid_sdk.SlaPoliciesApi(api_client)
    policy_id = 56 # int | 
    sla_policy_patch_request = pulsegrid_sdk.SlaPolicyPatchRequest() # SlaPolicyPatchRequest | 

    try:
        # Patch Sla Policy
        api_response = api_instance.patch_sla_policy_api_v1_sla_policies_policy_id_patch(policy_id, sla_policy_patch_request)
        print("The response of SlaPoliciesApi->patch_sla_policy_api_v1_sla_policies_policy_id_patch:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling SlaPoliciesApi->patch_sla_policy_api_v1_sla_policies_policy_id_patch: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **policy_id** | **int**|  | 
 **sla_policy_patch_request** | [**SlaPolicyPatchRequest**](SlaPolicyPatchRequest.md)|  | 

### Return type

[**SlaPolicyRead**](SlaPolicyRead.md)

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

