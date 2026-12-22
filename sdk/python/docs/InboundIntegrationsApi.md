# pulsegrid_sdk.InboundIntegrationsApi

All URIs are relative to *http://localhost*

Method | HTTP request | Description
------------- | ------------- | -------------
[**create_inbound_integration_api_v1_inbound_integrations_post**](InboundIntegrationsApi.md#create_inbound_integration_api_v1_inbound_integrations_post) | **POST** /api/v1/inbound-integrations | Create Inbound Integration
[**delete_inbound_integration_api_v1_inbound_integrations_integration_id_delete**](InboundIntegrationsApi.md#delete_inbound_integration_api_v1_inbound_integrations_integration_id_delete) | **DELETE** /api/v1/inbound-integrations/{integration_id} | Delete Inbound Integration
[**get_inbound_integration_api_v1_inbound_integrations_integration_id_get**](InboundIntegrationsApi.md#get_inbound_integration_api_v1_inbound_integrations_integration_id_get) | **GET** /api/v1/inbound-integrations/{integration_id} | Get Inbound Integration
[**ingest_alert_api_v1_ingest_ingest_token_post**](InboundIntegrationsApi.md#ingest_alert_api_v1_ingest_ingest_token_post) | **POST** /api/v1/ingest/{ingest_token} | Ingest Alert
[**list_inbound_integration_events_api_v1_inbound_integrations_integration_id_events_get**](InboundIntegrationsApi.md#list_inbound_integration_events_api_v1_inbound_integrations_integration_id_events_get) | **GET** /api/v1/inbound-integrations/{integration_id}/events | List Inbound Integration Events
[**list_inbound_integrations_api_v1_inbound_integrations_get**](InboundIntegrationsApi.md#list_inbound_integrations_api_v1_inbound_integrations_get) | **GET** /api/v1/inbound-integrations | List Inbound Integrations
[**patch_inbound_integration_api_v1_inbound_integrations_integration_id_patch**](InboundIntegrationsApi.md#patch_inbound_integration_api_v1_inbound_integrations_integration_id_patch) | **PATCH** /api/v1/inbound-integrations/{integration_id} | Patch Inbound Integration


# **create_inbound_integration_api_v1_inbound_integrations_post**
> InboundIntegrationRead create_inbound_integration_api_v1_inbound_integrations_post(inbound_integration_create_request)

Create Inbound Integration

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.inbound_integration_create_request import InboundIntegrationCreateRequest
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

# Configure API key authorization: APIKeyHeader
configuration.api_key['APIKeyHeader'] = os.environ["API_KEY"]

# Uncomment below to setup prefix (e.g. Bearer) for API key, if needed
# configuration.api_key_prefix['APIKeyHeader'] = 'Bearer'

configuration.access_token = os.environ["ACCESS_TOKEN"]

# Enter a context with an instance of the API client
with pulsegrid_sdk.ApiClient(configuration) as api_client:
    # Create an instance of the API class
    api_instance = pulsegrid_sdk.InboundIntegrationsApi(api_client)
    inbound_integration_create_request = pulsegrid_sdk.InboundIntegrationCreateRequest() # InboundIntegrationCreateRequest | 

    try:
        # Create Inbound Integration
        api_response = api_instance.create_inbound_integration_api_v1_inbound_integrations_post(inbound_integration_create_request)
        print("The response of InboundIntegrationsApi->create_inbound_integration_api_v1_inbound_integrations_post:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling InboundIntegrationsApi->create_inbound_integration_api_v1_inbound_integrations_post: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **inbound_integration_create_request** | [**InboundIntegrationCreateRequest**](InboundIntegrationCreateRequest.md)|  | 

### Return type

[**InboundIntegrationRead**](InboundIntegrationRead.md)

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

# **delete_inbound_integration_api_v1_inbound_integrations_integration_id_delete**
> delete_inbound_integration_api_v1_inbound_integrations_integration_id_delete(integration_id)

Delete Inbound Integration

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
    api_instance = pulsegrid_sdk.InboundIntegrationsApi(api_client)
    integration_id = 56 # int | 

    try:
        # Delete Inbound Integration
        api_instance.delete_inbound_integration_api_v1_inbound_integrations_integration_id_delete(integration_id)
    except Exception as e:
        print("Exception when calling InboundIntegrationsApi->delete_inbound_integration_api_v1_inbound_integrations_integration_id_delete: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **integration_id** | **int**|  | 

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

# **get_inbound_integration_api_v1_inbound_integrations_integration_id_get**
> InboundIntegrationRead get_inbound_integration_api_v1_inbound_integrations_integration_id_get(integration_id)

Get Inbound Integration

Issue #76: member-facing read — masked like the list endpoint.

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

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

# Configure API key authorization: APIKeyHeader
configuration.api_key['APIKeyHeader'] = os.environ["API_KEY"]

# Uncomment below to setup prefix (e.g. Bearer) for API key, if needed
# configuration.api_key_prefix['APIKeyHeader'] = 'Bearer'

configuration.access_token = os.environ["ACCESS_TOKEN"]

# Enter a context with an instance of the API client
with pulsegrid_sdk.ApiClient(configuration) as api_client:
    # Create an instance of the API class
    api_instance = pulsegrid_sdk.InboundIntegrationsApi(api_client)
    integration_id = 56 # int | 

    try:
        # Get Inbound Integration
        api_response = api_instance.get_inbound_integration_api_v1_inbound_integrations_integration_id_get(integration_id)
        print("The response of InboundIntegrationsApi->get_inbound_integration_api_v1_inbound_integrations_integration_id_get:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling InboundIntegrationsApi->get_inbound_integration_api_v1_inbound_integrations_integration_id_get: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **integration_id** | **int**|  | 

### Return type

[**InboundIntegrationRead**](InboundIntegrationRead.md)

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

# **ingest_alert_api_v1_ingest_ingest_token_post**
> IngestResponse ingest_alert_api_v1_ingest_ingest_token_post(ingest_token)

Ingest Alert

Store one inbound alert and optionally open an incident for it.

Unknown tokens get a 404 (existence is not leaked); a known token
whose integration was deactivated gets a 403 so the sending system
gets actionable feedback.

Issue #179: a repeat carrying the same ``external_id`` while the first
delivery's incident is still open is linked to that incident — its id is
returned in the receipt — instead of opening a duplicate; the opening
transition (and its dispatch) fires only on the first delivery.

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
    api_instance = pulsegrid_sdk.InboundIntegrationsApi(api_client)
    ingest_token = 'ingest_token_example' # str | 

    try:
        # Ingest Alert
        api_response = api_instance.ingest_alert_api_v1_ingest_ingest_token_post(ingest_token)
        print("The response of InboundIntegrationsApi->ingest_alert_api_v1_ingest_ingest_token_post:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling InboundIntegrationsApi->ingest_alert_api_v1_ingest_ingest_token_post: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **ingest_token** | **str**|  | 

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
**200** | Successful Response |  -  |
**422** | Validation Error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to Model list]](../README.md#documentation-for-models) [[Back to README]](../README.md)

# **list_inbound_integration_events_api_v1_inbound_integrations_integration_id_events_get**
> List[InboundEventRead] list_inbound_integration_events_api_v1_inbound_integrations_integration_id_events_get(integration_id)

List Inbound Integration Events

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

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
    api_instance = pulsegrid_sdk.InboundIntegrationsApi(api_client)
    integration_id = 56 # int | 

    try:
        # List Inbound Integration Events
        api_response = api_instance.list_inbound_integration_events_api_v1_inbound_integrations_integration_id_events_get(integration_id)
        print("The response of InboundIntegrationsApi->list_inbound_integration_events_api_v1_inbound_integrations_integration_id_events_get:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling InboundIntegrationsApi->list_inbound_integration_events_api_v1_inbound_integrations_integration_id_events_get: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **integration_id** | **int**|  | 

### Return type

[**List[InboundEventRead]**](InboundEventRead.md)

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

# **list_inbound_integrations_api_v1_inbound_integrations_get**
> List[InboundIntegrationRead] list_inbound_integrations_api_v1_inbound_integrations_get()

List Inbound Integrations

Issue #76: member-facing read — the ingest-token secret is masked
for everyone but a human writer role that configures the senders (a
write-scoped key's synthetic admin membership is masked too).

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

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

# Configure API key authorization: APIKeyHeader
configuration.api_key['APIKeyHeader'] = os.environ["API_KEY"]

# Uncomment below to setup prefix (e.g. Bearer) for API key, if needed
# configuration.api_key_prefix['APIKeyHeader'] = 'Bearer'

configuration.access_token = os.environ["ACCESS_TOKEN"]

# Enter a context with an instance of the API client
with pulsegrid_sdk.ApiClient(configuration) as api_client:
    # Create an instance of the API class
    api_instance = pulsegrid_sdk.InboundIntegrationsApi(api_client)

    try:
        # List Inbound Integrations
        api_response = api_instance.list_inbound_integrations_api_v1_inbound_integrations_get()
        print("The response of InboundIntegrationsApi->list_inbound_integrations_api_v1_inbound_integrations_get:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling InboundIntegrationsApi->list_inbound_integrations_api_v1_inbound_integrations_get: %s\n" % e)
```



### Parameters

This endpoint does not need any parameter.

### Return type

[**List[InboundIntegrationRead]**](InboundIntegrationRead.md)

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

# **patch_inbound_integration_api_v1_inbound_integrations_integration_id_patch**
> InboundIntegrationRead patch_inbound_integration_api_v1_inbound_integrations_integration_id_patch(integration_id, inbound_integration_patch_request)

Patch Inbound Integration

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.inbound_integration_patch_request import InboundIntegrationPatchRequest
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

# Configure API key authorization: APIKeyHeader
configuration.api_key['APIKeyHeader'] = os.environ["API_KEY"]

# Uncomment below to setup prefix (e.g. Bearer) for API key, if needed
# configuration.api_key_prefix['APIKeyHeader'] = 'Bearer'

configuration.access_token = os.environ["ACCESS_TOKEN"]

# Enter a context with an instance of the API client
with pulsegrid_sdk.ApiClient(configuration) as api_client:
    # Create an instance of the API class
    api_instance = pulsegrid_sdk.InboundIntegrationsApi(api_client)
    integration_id = 56 # int | 
    inbound_integration_patch_request = pulsegrid_sdk.InboundIntegrationPatchRequest() # InboundIntegrationPatchRequest | 

    try:
        # Patch Inbound Integration
        api_response = api_instance.patch_inbound_integration_api_v1_inbound_integrations_integration_id_patch(integration_id, inbound_integration_patch_request)
        print("The response of InboundIntegrationsApi->patch_inbound_integration_api_v1_inbound_integrations_integration_id_patch:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling InboundIntegrationsApi->patch_inbound_integration_api_v1_inbound_integrations_integration_id_patch: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **integration_id** | **int**|  | 
 **inbound_integration_patch_request** | [**InboundIntegrationPatchRequest**](InboundIntegrationPatchRequest.md)|  | 

### Return type

[**InboundIntegrationRead**](InboundIntegrationRead.md)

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

