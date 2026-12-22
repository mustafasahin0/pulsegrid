# pulsegrid_sdk.WorkflowsApi

All URIs are relative to *http://localhost*

Method | HTTP request | Description
------------- | ------------- | -------------
[**create_workflow_api_v1_workflows_post**](WorkflowsApi.md#create_workflow_api_v1_workflows_post) | **POST** /api/v1/workflows | Create Workflow
[**delete_workflow_api_v1_workflows_workflow_id_delete**](WorkflowsApi.md#delete_workflow_api_v1_workflows_workflow_id_delete) | **DELETE** /api/v1/workflows/{workflow_id} | Delete Workflow
[**list_workflow_runs_api_v1_workflows_workflow_id_runs_get**](WorkflowsApi.md#list_workflow_runs_api_v1_workflows_workflow_id_runs_get) | **GET** /api/v1/workflows/{workflow_id}/runs | List Workflow Runs
[**list_workflows_api_v1_workflows_get**](WorkflowsApi.md#list_workflows_api_v1_workflows_get) | **GET** /api/v1/workflows | List Workflows
[**run_workflow_now_api_v1_workflows_workflow_id_run_now_post**](WorkflowsApi.md#run_workflow_now_api_v1_workflows_workflow_id_run_now_post) | **POST** /api/v1/workflows/{workflow_id}/run-now | Run Workflow Now
[**update_workflow_api_v1_workflows_workflow_id_patch**](WorkflowsApi.md#update_workflow_api_v1_workflows_workflow_id_patch) | **PATCH** /api/v1/workflows/{workflow_id} | Update Workflow


# **create_workflow_api_v1_workflows_post**
> SyntheticWorkflowRead create_workflow_api_v1_workflows_post(synthetic_workflow_create_request)

Create Workflow

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.synthetic_workflow_create_request import SyntheticWorkflowCreateRequest
from pulsegrid_sdk.models.synthetic_workflow_read import SyntheticWorkflowRead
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
    api_instance = pulsegrid_sdk.WorkflowsApi(api_client)
    synthetic_workflow_create_request = pulsegrid_sdk.SyntheticWorkflowCreateRequest() # SyntheticWorkflowCreateRequest | 

    try:
        # Create Workflow
        api_response = api_instance.create_workflow_api_v1_workflows_post(synthetic_workflow_create_request)
        print("The response of WorkflowsApi->create_workflow_api_v1_workflows_post:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling WorkflowsApi->create_workflow_api_v1_workflows_post: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **synthetic_workflow_create_request** | [**SyntheticWorkflowCreateRequest**](SyntheticWorkflowCreateRequest.md)|  | 

### Return type

[**SyntheticWorkflowRead**](SyntheticWorkflowRead.md)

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

# **delete_workflow_api_v1_workflows_workflow_id_delete**
> delete_workflow_api_v1_workflows_workflow_id_delete(workflow_id)

Delete Workflow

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
    api_instance = pulsegrid_sdk.WorkflowsApi(api_client)
    workflow_id = 56 # int | 

    try:
        # Delete Workflow
        api_instance.delete_workflow_api_v1_workflows_workflow_id_delete(workflow_id)
    except Exception as e:
        print("Exception when calling WorkflowsApi->delete_workflow_api_v1_workflows_workflow_id_delete: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **workflow_id** | **int**|  | 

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

# **list_workflow_runs_api_v1_workflows_workflow_id_runs_get**
> List[SyntheticRunRead] list_workflow_runs_api_v1_workflows_workflow_id_runs_get(workflow_id, limit=limit)

List Workflow Runs

Recent runs for *workflow_id*, newest first (drives the history drawer).

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.synthetic_run_read import SyntheticRunRead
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
    api_instance = pulsegrid_sdk.WorkflowsApi(api_client)
    workflow_id = 56 # int | 
    limit = 20 # int |  (optional) (default to 20)

    try:
        # List Workflow Runs
        api_response = api_instance.list_workflow_runs_api_v1_workflows_workflow_id_runs_get(workflow_id, limit=limit)
        print("The response of WorkflowsApi->list_workflow_runs_api_v1_workflows_workflow_id_runs_get:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling WorkflowsApi->list_workflow_runs_api_v1_workflows_workflow_id_runs_get: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **workflow_id** | **int**|  | 
 **limit** | **int**|  | [optional] [default to 20]

### Return type

[**List[SyntheticRunRead]**](SyntheticRunRead.md)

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

# **list_workflows_api_v1_workflows_get**
> List[SyntheticWorkflowRead] list_workflows_api_v1_workflows_get()

List Workflows

The org's workflows — member-facing read.

Issue #113: step header/body credentials are masked for everyone but a
human writer role; a write-scoped API key's synthetic admin membership
is masked too.

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.synthetic_workflow_read import SyntheticWorkflowRead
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
    api_instance = pulsegrid_sdk.WorkflowsApi(api_client)

    try:
        # List Workflows
        api_response = api_instance.list_workflows_api_v1_workflows_get()
        print("The response of WorkflowsApi->list_workflows_api_v1_workflows_get:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling WorkflowsApi->list_workflows_api_v1_workflows_get: %s\n" % e)
```



### Parameters

This endpoint does not need any parameter.

### Return type

[**List[SyntheticWorkflowRead]**](SyntheticWorkflowRead.md)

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

# **run_workflow_now_api_v1_workflows_workflow_id_run_now_post**
> SyntheticRunRead run_workflow_now_api_v1_workflows_workflow_id_run_now_post(workflow_id)

Run Workflow Now

Execute the workflow immediately and persist the run.

Same runner and persistence rules as the worker's scheduled sweep; the
response carries the per-step results for instant feedback.

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.synthetic_run_read import SyntheticRunRead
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
    api_instance = pulsegrid_sdk.WorkflowsApi(api_client)
    workflow_id = 56 # int | 

    try:
        # Run Workflow Now
        api_response = api_instance.run_workflow_now_api_v1_workflows_workflow_id_run_now_post(workflow_id)
        print("The response of WorkflowsApi->run_workflow_now_api_v1_workflows_workflow_id_run_now_post:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling WorkflowsApi->run_workflow_now_api_v1_workflows_workflow_id_run_now_post: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **workflow_id** | **int**|  | 

### Return type

[**SyntheticRunRead**](SyntheticRunRead.md)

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

# **update_workflow_api_v1_workflows_workflow_id_patch**
> SyntheticWorkflowRead update_workflow_api_v1_workflows_workflow_id_patch(workflow_id, synthetic_workflow_update_request)

Update Workflow

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.synthetic_workflow_read import SyntheticWorkflowRead
from pulsegrid_sdk.models.synthetic_workflow_update_request import SyntheticWorkflowUpdateRequest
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
    api_instance = pulsegrid_sdk.WorkflowsApi(api_client)
    workflow_id = 56 # int | 
    synthetic_workflow_update_request = pulsegrid_sdk.SyntheticWorkflowUpdateRequest() # SyntheticWorkflowUpdateRequest | 

    try:
        # Update Workflow
        api_response = api_instance.update_workflow_api_v1_workflows_workflow_id_patch(workflow_id, synthetic_workflow_update_request)
        print("The response of WorkflowsApi->update_workflow_api_v1_workflows_workflow_id_patch:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling WorkflowsApi->update_workflow_api_v1_workflows_workflow_id_patch: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **workflow_id** | **int**|  | 
 **synthetic_workflow_update_request** | [**SyntheticWorkflowUpdateRequest**](SyntheticWorkflowUpdateRequest.md)|  | 

### Return type

[**SyntheticWorkflowRead**](SyntheticWorkflowRead.md)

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

