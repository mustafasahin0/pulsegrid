# pulsegrid_sdk.WebhooksApi

All URIs are relative to *http://localhost*

Method | HTTP request | Description
------------- | ------------- | -------------
[**create_webhook_api_v1_webhooks_post**](WebhooksApi.md#create_webhook_api_v1_webhooks_post) | **POST** /api/v1/webhooks | Create Webhook
[**delete_webhook_api_v1_webhooks_webhook_id_delete**](WebhooksApi.md#delete_webhook_api_v1_webhooks_webhook_id_delete) | **DELETE** /api/v1/webhooks/{webhook_id} | Delete Webhook
[**list_deliveries_api_v1_webhooks_webhook_id_deliveries_get**](WebhooksApi.md#list_deliveries_api_v1_webhooks_webhook_id_deliveries_get) | **GET** /api/v1/webhooks/{webhook_id}/deliveries | List Deliveries
[**list_webhooks_api_v1_webhooks_get**](WebhooksApi.md#list_webhooks_api_v1_webhooks_get) | **GET** /api/v1/webhooks | List Webhooks
[**retry_delivery_api_v1_webhooks_webhook_id_deliveries_delivery_id_replay_post**](WebhooksApi.md#retry_delivery_api_v1_webhooks_webhook_id_deliveries_delivery_id_replay_post) | **POST** /api/v1/webhooks/{webhook_id}/deliveries/{delivery_id}/replay | Retry Delivery
[**reveal_secret_api_v1_webhooks_webhook_id_secret_get**](WebhooksApi.md#reveal_secret_api_v1_webhooks_webhook_id_secret_get) | **GET** /api/v1/webhooks/{webhook_id}/secret | Reveal Secret
[**test_webhook_api_v1_webhooks_webhook_id_test_post**](WebhooksApi.md#test_webhook_api_v1_webhooks_webhook_id_test_post) | **POST** /api/v1/webhooks/{webhook_id}/test | Test Webhook
[**update_webhook_api_v1_webhooks_webhook_id_patch**](WebhooksApi.md#update_webhook_api_v1_webhooks_webhook_id_patch) | **PATCH** /api/v1/webhooks/{webhook_id} | Update Webhook


# **create_webhook_api_v1_webhooks_post**
> WebhookRead create_webhook_api_v1_webhooks_post(webhook_create_request)

Create Webhook

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.webhook_create_request import WebhookCreateRequest
from pulsegrid_sdk.models.webhook_read import WebhookRead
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
    api_instance = pulsegrid_sdk.WebhooksApi(api_client)
    webhook_create_request = pulsegrid_sdk.WebhookCreateRequest() # WebhookCreateRequest | 

    try:
        # Create Webhook
        api_response = api_instance.create_webhook_api_v1_webhooks_post(webhook_create_request)
        print("The response of WebhooksApi->create_webhook_api_v1_webhooks_post:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling WebhooksApi->create_webhook_api_v1_webhooks_post: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **webhook_create_request** | [**WebhookCreateRequest**](WebhookCreateRequest.md)|  | 

### Return type

[**WebhookRead**](WebhookRead.md)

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

# **delete_webhook_api_v1_webhooks_webhook_id_delete**
> delete_webhook_api_v1_webhooks_webhook_id_delete(webhook_id)

Delete Webhook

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
    api_instance = pulsegrid_sdk.WebhooksApi(api_client)
    webhook_id = 56 # int | 

    try:
        # Delete Webhook
        api_instance.delete_webhook_api_v1_webhooks_webhook_id_delete(webhook_id)
    except Exception as e:
        print("Exception when calling WebhooksApi->delete_webhook_api_v1_webhooks_webhook_id_delete: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **webhook_id** | **int**|  | 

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

# **list_deliveries_api_v1_webhooks_webhook_id_deliveries_get**
> List[WebhookDeliveryRead] list_deliveries_api_v1_webhooks_webhook_id_deliveries_get(webhook_id, limit=limit, status=status)

List Deliveries

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.webhook_delivery_read import WebhookDeliveryRead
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
    api_instance = pulsegrid_sdk.WebhooksApi(api_client)
    webhook_id = 56 # int | 
    limit = 50 # int |  (optional) (default to 50)
    status = 'status_example' # str | Filter by status (delivered|retry_scheduled|failed|dead) (optional)

    try:
        # List Deliveries
        api_response = api_instance.list_deliveries_api_v1_webhooks_webhook_id_deliveries_get(webhook_id, limit=limit, status=status)
        print("The response of WebhooksApi->list_deliveries_api_v1_webhooks_webhook_id_deliveries_get:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling WebhooksApi->list_deliveries_api_v1_webhooks_webhook_id_deliveries_get: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **webhook_id** | **int**|  | 
 **limit** | **int**|  | [optional] [default to 50]
 **status** | **str**| Filter by status (delivered|retry_scheduled|failed|dead) | [optional] 

### Return type

[**List[WebhookDeliveryRead]**](WebhookDeliveryRead.md)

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

# **list_webhooks_api_v1_webhooks_get**
> List[WebhookRead] list_webhooks_api_v1_webhooks_get()

List Webhooks

Issue #124: member-facing read — the endpoint URL is masked for
everyone but a human writer role that configures the receiver (a
write-scoped key's synthetic admin membership is masked too).

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.webhook_read import WebhookRead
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
    api_instance = pulsegrid_sdk.WebhooksApi(api_client)

    try:
        # List Webhooks
        api_response = api_instance.list_webhooks_api_v1_webhooks_get()
        print("The response of WebhooksApi->list_webhooks_api_v1_webhooks_get:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling WebhooksApi->list_webhooks_api_v1_webhooks_get: %s\n" % e)
```



### Parameters

This endpoint does not need any parameter.

### Return type

[**List[WebhookRead]**](WebhookRead.md)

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

# **retry_delivery_api_v1_webhooks_webhook_id_deliveries_delivery_id_replay_post**
> WebhookDeliveryRead retry_delivery_api_v1_webhooks_webhook_id_deliveries_delivery_id_replay_post(webhook_id, delivery_id)

Retry Delivery

Manually replay a terminal (``failed``/``dead``) delivery (V14.1).

Re-POSTs the stored payload verbatim as a fresh attempt
(``attempt = max attempt in group + 1``, same ``group_id``) with the
normal retry scheduling. Non-terminal rows (including
``retry_scheduled`` and already-``delivered`` rows) are a 409 — a
scheduled retry will fire on its own, and a delivered payload needs
no replay. Issue #168: a row superseded by a higher attempt in its
group is a 409 too — only the group's *latest* attempt may be
replayed, mirroring the worker sweep's superseded guard
(:func:`app.worker.retry_due_webhook_deliveries`), so an
already-delivered logical delivery is never re-sent through an old
``failed`` row (the source row keeps its failed status forever, so
the status check alone never rejects it).

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.webhook_delivery_read import WebhookDeliveryRead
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
    api_instance = pulsegrid_sdk.WebhooksApi(api_client)
    webhook_id = 56 # int | 
    delivery_id = 56 # int | 

    try:
        # Retry Delivery
        api_response = api_instance.retry_delivery_api_v1_webhooks_webhook_id_deliveries_delivery_id_replay_post(webhook_id, delivery_id)
        print("The response of WebhooksApi->retry_delivery_api_v1_webhooks_webhook_id_deliveries_delivery_id_replay_post:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling WebhooksApi->retry_delivery_api_v1_webhooks_webhook_id_deliveries_delivery_id_replay_post: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **webhook_id** | **int**|  | 
 **delivery_id** | **int**|  | 

### Return type

[**WebhookDeliveryRead**](WebhookDeliveryRead.md)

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

# **reveal_secret_api_v1_webhooks_webhook_id_secret_get**
> WebhookSecret reveal_secret_api_v1_webhooks_webhook_id_secret_get(webhook_id)

Reveal Secret

Full signing secret, fetched on demand (the list/create responses
only ever carry ``secret_hint``).

Issue #182: possession of the secret lets a caller forge validly signed
deliveries to the endpoint, so every reveal appends an audit row (actor
+ webhook id + client ip) like the other credential lifecycle events.
The secret value itself is never written to the audit log.

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.webhook_secret import WebhookSecret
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
    api_instance = pulsegrid_sdk.WebhooksApi(api_client)
    webhook_id = 56 # int | 

    try:
        # Reveal Secret
        api_response = api_instance.reveal_secret_api_v1_webhooks_webhook_id_secret_get(webhook_id)
        print("The response of WebhooksApi->reveal_secret_api_v1_webhooks_webhook_id_secret_get:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling WebhooksApi->reveal_secret_api_v1_webhooks_webhook_id_secret_get: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **webhook_id** | **int**|  | 

### Return type

[**WebhookSecret**](WebhookSecret.md)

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

# **test_webhook_api_v1_webhooks_webhook_id_test_post**
> WebhookTestResult test_webhook_api_v1_webhooks_webhook_id_test_post(webhook_id)

Test Webhook

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.webhook_test_result import WebhookTestResult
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
    api_instance = pulsegrid_sdk.WebhooksApi(api_client)
    webhook_id = 56 # int | 

    try:
        # Test Webhook
        api_response = api_instance.test_webhook_api_v1_webhooks_webhook_id_test_post(webhook_id)
        print("The response of WebhooksApi->test_webhook_api_v1_webhooks_webhook_id_test_post:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling WebhooksApi->test_webhook_api_v1_webhooks_webhook_id_test_post: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **webhook_id** | **int**|  | 

### Return type

[**WebhookTestResult**](WebhookTestResult.md)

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

# **update_webhook_api_v1_webhooks_webhook_id_patch**
> WebhookRead update_webhook_api_v1_webhooks_webhook_id_patch(webhook_id, webhook_patch_request)

Update Webhook

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.webhook_patch_request import WebhookPatchRequest
from pulsegrid_sdk.models.webhook_read import WebhookRead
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
    api_instance = pulsegrid_sdk.WebhooksApi(api_client)
    webhook_id = 56 # int | 
    webhook_patch_request = pulsegrid_sdk.WebhookPatchRequest() # WebhookPatchRequest | 

    try:
        # Update Webhook
        api_response = api_instance.update_webhook_api_v1_webhooks_webhook_id_patch(webhook_id, webhook_patch_request)
        print("The response of WebhooksApi->update_webhook_api_v1_webhooks_webhook_id_patch:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling WebhooksApi->update_webhook_api_v1_webhooks_webhook_id_patch: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **webhook_id** | **int**|  | 
 **webhook_patch_request** | [**WebhookPatchRequest**](WebhookPatchRequest.md)|  | 

### Return type

[**WebhookRead**](WebhookRead.md)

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

