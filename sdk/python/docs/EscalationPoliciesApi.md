# pulsegrid_sdk.EscalationPoliciesApi

All URIs are relative to *http://localhost*

Method | HTTP request | Description
------------- | ------------- | -------------
[**create_escalation_policy_api_v1_escalation_policies_post**](EscalationPoliciesApi.md#create_escalation_policy_api_v1_escalation_policies_post) | **POST** /api/v1/escalation-policies | Create Escalation Policy
[**delete_escalation_policy_api_v1_escalation_policies_policy_id_delete**](EscalationPoliciesApi.md#delete_escalation_policy_api_v1_escalation_policies_policy_id_delete) | **DELETE** /api/v1/escalation-policies/{policy_id} | Delete Escalation Policy
[**get_escalation_policy_api_v1_escalation_policies_policy_id_get**](EscalationPoliciesApi.md#get_escalation_policy_api_v1_escalation_policies_policy_id_get) | **GET** /api/v1/escalation-policies/{policy_id} | Get Escalation Policy
[**list_escalation_policies_api_v1_escalation_policies_get**](EscalationPoliciesApi.md#list_escalation_policies_api_v1_escalation_policies_get) | **GET** /api/v1/escalation-policies | List Escalation Policies
[**update_escalation_policy_api_v1_escalation_policies_policy_id_patch**](EscalationPoliciesApi.md#update_escalation_policy_api_v1_escalation_policies_policy_id_patch) | **PATCH** /api/v1/escalation-policies/{policy_id} | Update Escalation Policy


# **create_escalation_policy_api_v1_escalation_policies_post**
> EscalationPolicyRead create_escalation_policy_api_v1_escalation_policies_post(escalation_policy_create_request)

Create Escalation Policy

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.escalation_policy_create_request import EscalationPolicyCreateRequest
from pulsegrid_sdk.models.escalation_policy_read import EscalationPolicyRead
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
    api_instance = pulsegrid_sdk.EscalationPoliciesApi(api_client)
    escalation_policy_create_request = pulsegrid_sdk.EscalationPolicyCreateRequest() # EscalationPolicyCreateRequest | 

    try:
        # Create Escalation Policy
        api_response = api_instance.create_escalation_policy_api_v1_escalation_policies_post(escalation_policy_create_request)
        print("The response of EscalationPoliciesApi->create_escalation_policy_api_v1_escalation_policies_post:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling EscalationPoliciesApi->create_escalation_policy_api_v1_escalation_policies_post: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **escalation_policy_create_request** | [**EscalationPolicyCreateRequest**](EscalationPolicyCreateRequest.md)|  | 

### Return type

[**EscalationPolicyRead**](EscalationPolicyRead.md)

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

# **delete_escalation_policy_api_v1_escalation_policies_policy_id_delete**
> delete_escalation_policy_api_v1_escalation_policies_policy_id_delete(policy_id)

Delete Escalation Policy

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
    api_instance = pulsegrid_sdk.EscalationPoliciesApi(api_client)
    policy_id = 56 # int | 

    try:
        # Delete Escalation Policy
        api_instance.delete_escalation_policy_api_v1_escalation_policies_policy_id_delete(policy_id)
    except Exception as e:
        print("Exception when calling EscalationPoliciesApi->delete_escalation_policy_api_v1_escalation_policies_policy_id_delete: %s\n" % e)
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

# **get_escalation_policy_api_v1_escalation_policies_policy_id_get**
> EscalationPolicyRead get_escalation_policy_api_v1_escalation_policies_policy_id_get(policy_id)

Get Escalation Policy

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.escalation_policy_read import EscalationPolicyRead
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
    api_instance = pulsegrid_sdk.EscalationPoliciesApi(api_client)
    policy_id = 56 # int | 

    try:
        # Get Escalation Policy
        api_response = api_instance.get_escalation_policy_api_v1_escalation_policies_policy_id_get(policy_id)
        print("The response of EscalationPoliciesApi->get_escalation_policy_api_v1_escalation_policies_policy_id_get:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling EscalationPoliciesApi->get_escalation_policy_api_v1_escalation_policies_policy_id_get: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **policy_id** | **int**|  | 

### Return type

[**EscalationPolicyRead**](EscalationPolicyRead.md)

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

# **list_escalation_policies_api_v1_escalation_policies_get**
> List[EscalationPolicyRead] list_escalation_policies_api_v1_escalation_policies_get()

List Escalation Policies

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.escalation_policy_read import EscalationPolicyRead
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
    api_instance = pulsegrid_sdk.EscalationPoliciesApi(api_client)

    try:
        # List Escalation Policies
        api_response = api_instance.list_escalation_policies_api_v1_escalation_policies_get()
        print("The response of EscalationPoliciesApi->list_escalation_policies_api_v1_escalation_policies_get:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling EscalationPoliciesApi->list_escalation_policies_api_v1_escalation_policies_get: %s\n" % e)
```



### Parameters

This endpoint does not need any parameter.

### Return type

[**List[EscalationPolicyRead]**](EscalationPolicyRead.md)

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

# **update_escalation_policy_api_v1_escalation_policies_policy_id_patch**
> EscalationPolicyRead update_escalation_policy_api_v1_escalation_policies_policy_id_patch(policy_id, escalation_policy_update_request)

Update Escalation Policy

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.escalation_policy_read import EscalationPolicyRead
from pulsegrid_sdk.models.escalation_policy_update_request import EscalationPolicyUpdateRequest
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
    api_instance = pulsegrid_sdk.EscalationPoliciesApi(api_client)
    policy_id = 56 # int | 
    escalation_policy_update_request = pulsegrid_sdk.EscalationPolicyUpdateRequest() # EscalationPolicyUpdateRequest | 

    try:
        # Update Escalation Policy
        api_response = api_instance.update_escalation_policy_api_v1_escalation_policies_policy_id_patch(policy_id, escalation_policy_update_request)
        print("The response of EscalationPoliciesApi->update_escalation_policy_api_v1_escalation_policies_policy_id_patch:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling EscalationPoliciesApi->update_escalation_policy_api_v1_escalation_policies_policy_id_patch: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **policy_id** | **int**|  | 
 **escalation_policy_update_request** | [**EscalationPolicyUpdateRequest**](EscalationPolicyUpdateRequest.md)|  | 

### Return type

[**EscalationPolicyRead**](EscalationPolicyRead.md)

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

