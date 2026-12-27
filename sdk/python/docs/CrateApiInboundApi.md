# pulsegrid_sdk.CrateApiInboundApi

All URIs are relative to *http://localhost*

Method | HTTP request | Description
------------- | ------------- | -------------
[**create_inbound_integration**](CrateApiInboundApi.md#create_inbound_integration) | **POST** /api/v1/inbound-integrations | 
[**delete_inbound_integration**](CrateApiInboundApi.md#delete_inbound_integration) | **DELETE** /api/v1/inbound-integrations/{integration_id} | 
[**get_inbound_integration**](CrateApiInboundApi.md#get_inbound_integration) | **GET** /api/v1/inbound-integrations/{integration_id} | 
[**ingest_alert**](CrateApiInboundApi.md#ingest_alert) | **POST** /api/v1/ingest/{ingest_token} | 
[**list_inbound_integration_events**](CrateApiInboundApi.md#list_inbound_integration_events) | **GET** /api/v1/inbound-integrations/{integration_id}/events | 
[**list_inbound_integrations**](CrateApiInboundApi.md#list_inbound_integrations) | **GET** /api/v1/inbound-integrations | 
[**patch_inbound_integration**](CrateApiInboundApi.md#patch_inbound_integration) | **PATCH** /api/v1/inbound-integrations/{integration_id} | 


# **create_inbound_integration**
> InboundIntegrationRead create_inbound_integration(body)

### Example


```python
import pulsegrid_sdk
from pulsegrid_sdk.models.inbound_integration_read import InboundIntegrationRead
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
    api_instance = pulsegrid_sdk.CrateApiInboundApi(api_client)
    body = None # object | InboundIntegrationCreateRequest

    try:
        api_response = api_instance.create_inbound_integration(body)
        print("The response of CrateApiInboundApi->create_inbound_integration:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling CrateApiInboundApi->create_inbound_integration: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **body** | **object**| InboundIntegrationCreateRequest | 

### Return type

[**InboundIntegrationRead**](InboundIntegrationRead.md)

### Authorization

No authorization required

### HTTP request headers

 - **Content-Type**: application/json
 - **Accept**: application/json

### HTTP response details

| Status code | Description | Response headers |
|-------------|-------------|------------------|
**201** | Created inbound integration |  -  |
**401** | Unauthorized |  -  |
**403** | Requires role: owner, admin |  -  |
**422** | Validation error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to Model list]](../README.md#documentation-for-models) [[Back to README]](../README.md)

# **delete_inbound_integration**
> delete_inbound_integration(integration_id)

### Example


```python
import pulsegrid_sdk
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
    api_instance = pulsegrid_sdk.CrateApiInboundApi(api_client)
    integration_id = 56 # int | Integration id

    try:
        api_instance.delete_inbound_integration(integration_id)
    except Exception as e:
        print("Exception when calling CrateApiInboundApi->delete_inbound_integration: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **integration_id** | **int**| Integration id | 

### Return type

void (empty response body)

### Authorization

No authorization required

### HTTP request headers

 - **Content-Type**: Not defined
 - **Accept**: Not defined

### HTTP response details

| Status code | Description | Response headers |
|-------------|-------------|------------------|
**204** | Inbound integration deleted |  -  |
**401** | Unauthorized |  -  |
**403** | Requires role: owner, admin |  -  |
**404** | Inbound integration not found |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to Model list]](../README.md#documentation-for-models) [[Back to README]](../README.md)

# **get_inbound_integration**
> InboundIntegrationRead get_inbound_integration(integration_id)

### Example


```python
import pulsegrid_sdk
from pulsegrid_sdk.models.inbound_integration_read import InboundIntegrationRead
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
    api_instance = pulsegrid_sdk.CrateApiInboundApi(api_client)
    integration_id = 56 # int | Integration id

    try:
        api_response = api_instance.get_inbound_integration(integration_id)
        print("The response of CrateApiInboundApi->get_inbound_integration:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling CrateApiInboundApi->get_inbound_integration: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **integration_id** | **int**| Integration id | 

### Return type

[**InboundIntegrationRead**](InboundIntegrationRead.md)

### Authorization

No authorization required

### HTTP request headers

 - **Content-Type**: Not defined
 - **Accept**: application/json

### HTTP response details

| Status code | Description | Response headers |
|-------------|-------------|------------------|
**200** | Inbound integration |  -  |
**401** | Unauthorized |  -  |
**404** | Inbound integration not found |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to Model list]](../README.md#documentation-for-models) [[Back to README]](../README.md)

# **ingest_alert**
> IngestResponse ingest_alert(ingest_token)

### Example


```python
import pulsegrid_sdk
from pulsegrid_sdk.models.ingest_response import IngestResponse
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
    api_instance = pulsegrid_sdk.CrateApiInboundApi(api_client)
    ingest_token = 'ingest_token_example' # str | Ingest token

    try:
        api_response = api_instance.ingest_alert(ingest_token)
        print("The response of CrateApiInboundApi->ingest_alert:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling CrateApiInboundApi->ingest_alert: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **ingest_token** | **str**| Ingest token | 

### Return type

[**IngestResponse**](IngestResponse.md)

### Authorization

No authorization required

### HTTP request headers

 - **Content-Type**: Not defined
 - **Accept**: application/json

### HTTP response details

| Status code | Description | Response headers |
|-------------|-------------|------------------|
**200** | Alert received |  -  |
**403** | Inbound integration is inactive |  -  |
**404** | Inbound integration not found |  -  |
**413** | Request body too large |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to Model list]](../README.md#documentation-for-models) [[Back to README]](../README.md)

# **list_inbound_integration_events**
> List[InboundEventRead] list_inbound_integration_events(integration_id)

### Example


```python
import pulsegrid_sdk
from pulsegrid_sdk.models.inbound_event_read import InboundEventRead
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
    api_instance = pulsegrid_sdk.CrateApiInboundApi(api_client)
    integration_id = 56 # int | Integration id

    try:
        api_response = api_instance.list_inbound_integration_events(integration_id)
        print("The response of CrateApiInboundApi->list_inbound_integration_events:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling CrateApiInboundApi->list_inbound_integration_events: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **integration_id** | **int**| Integration id | 

### Return type

[**List[InboundEventRead]**](InboundEventRead.md)

### Authorization

No authorization required

### HTTP request headers

 - **Content-Type**: Not defined
 - **Accept**: application/json

### HTTP response details

| Status code | Description | Response headers |
|-------------|-------------|------------------|
**200** | Recent events for the integration |  -  |
**401** | Unauthorized |  -  |
**404** | Inbound integration not found |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to Model list]](../README.md#documentation-for-models) [[Back to README]](../README.md)

# **list_inbound_integrations**
> List[InboundIntegrationRead] list_inbound_integrations()

### Example

* Api Key Authentication (ApiKeyHeader):
* Bearer (JWT) Authentication (bearer_auth):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.inbound_integration_read import InboundIntegrationRead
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
    api_instance = pulsegrid_sdk.CrateApiInboundApi(api_client)

    try:
        api_response = api_instance.list_inbound_integrations()
        print("The response of CrateApiInboundApi->list_inbound_integrations:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling CrateApiInboundApi->list_inbound_integrations: %s\n" % e)
```



### Parameters

This endpoint does not need any parameter.

### Return type

[**List[InboundIntegrationRead]**](InboundIntegrationRead.md)

### Authorization

[ApiKeyHeader](../README.md#ApiKeyHeader), [bearer_auth](../README.md#bearer_auth)

### HTTP request headers

 - **Content-Type**: Not defined
 - **Accept**: application/json

### HTTP response details

| Status code | Description | Response headers |
|-------------|-------------|------------------|
**200** | Inbound integrations for the current org |  -  |
**401** | Unauthorized |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to Model list]](../README.md#documentation-for-models) [[Back to README]](../README.md)

# **patch_inbound_integration**
> InboundIntegrationRead patch_inbound_integration(integration_id, body)

### Example


```python
import pulsegrid_sdk
from pulsegrid_sdk.models.inbound_integration_read import InboundIntegrationRead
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
    api_instance = pulsegrid_sdk.CrateApiInboundApi(api_client)
    integration_id = 56 # int | Integration id
    body = None # object | InboundIntegrationPatchRequest

    try:
        api_response = api_instance.patch_inbound_integration(integration_id, body)
        print("The response of CrateApiInboundApi->patch_inbound_integration:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling CrateApiInboundApi->patch_inbound_integration: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **integration_id** | **int**| Integration id | 
 **body** | **object**| InboundIntegrationPatchRequest | 

### Return type

[**InboundIntegrationRead**](InboundIntegrationRead.md)

### Authorization

No authorization required

### HTTP request headers

 - **Content-Type**: application/json
 - **Accept**: application/json

### HTTP response details

| Status code | Description | Response headers |
|-------------|-------------|------------------|
**200** | Updated inbound integration |  -  |
**401** | Unauthorized |  -  |
**403** | Requires role: owner, admin |  -  |
**404** | Inbound integration not found |  -  |
**422** | Validation error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to Model list]](../README.md#documentation-for-models) [[Back to README]](../README.md)

