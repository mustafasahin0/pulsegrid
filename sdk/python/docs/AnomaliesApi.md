# pulsegrid_sdk.AnomaliesApi

All URIs are relative to *http://localhost*

Method | HTTP request | Description
------------- | ------------- | -------------
[**acknowledge_anomaly_event_api_v1_anomalies_events_event_id_ack_post**](AnomaliesApi.md#acknowledge_anomaly_event_api_v1_anomalies_events_event_id_ack_post) | **POST** /api/v1/anomalies/events/{event_id}/ack | Acknowledge Anomaly Event
[**create_anomaly_rule_api_v1_anomalies_rules_post**](AnomaliesApi.md#create_anomaly_rule_api_v1_anomalies_rules_post) | **POST** /api/v1/anomalies/rules | Create Anomaly Rule
[**delete_anomaly_rule_api_v1_anomalies_rules_rule_id_delete**](AnomaliesApi.md#delete_anomaly_rule_api_v1_anomalies_rules_rule_id_delete) | **DELETE** /api/v1/anomalies/rules/{rule_id} | Delete Anomaly Rule
[**evaluate_monitor_api_v1_anomalies_evaluate_monitor_id_post**](AnomaliesApi.md#evaluate_monitor_api_v1_anomalies_evaluate_monitor_id_post) | **POST** /api/v1/anomalies/evaluate/{monitor_id} | Evaluate Monitor
[**get_anomaly_rule_api_v1_anomalies_rules_rule_id_get**](AnomaliesApi.md#get_anomaly_rule_api_v1_anomalies_rules_rule_id_get) | **GET** /api/v1/anomalies/rules/{rule_id} | Get Anomaly Rule
[**list_anomaly_events_api_v1_anomalies_events_get**](AnomaliesApi.md#list_anomaly_events_api_v1_anomalies_events_get) | **GET** /api/v1/anomalies/events | List Anomaly Events
[**list_anomaly_rules_api_v1_anomalies_rules_get**](AnomaliesApi.md#list_anomaly_rules_api_v1_anomalies_rules_get) | **GET** /api/v1/anomalies/rules | List Anomaly Rules
[**patch_anomaly_rule_api_v1_anomalies_rules_rule_id_patch**](AnomaliesApi.md#patch_anomaly_rule_api_v1_anomalies_rules_rule_id_patch) | **PATCH** /api/v1/anomalies/rules/{rule_id} | Patch Anomaly Rule


# **acknowledge_anomaly_event_api_v1_anomalies_events_event_id_ack_post**
> AnomalyEventRead acknowledge_anomaly_event_api_v1_anomalies_events_event_id_ack_post(event_id)

Acknowledge Anomaly Event

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.anomaly_event_read import AnomalyEventRead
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
    api_instance = pulsegrid_sdk.AnomaliesApi(api_client)
    event_id = 56 # int | 

    try:
        # Acknowledge Anomaly Event
        api_response = api_instance.acknowledge_anomaly_event_api_v1_anomalies_events_event_id_ack_post(event_id)
        print("The response of AnomaliesApi->acknowledge_anomaly_event_api_v1_anomalies_events_event_id_ack_post:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling AnomaliesApi->acknowledge_anomaly_event_api_v1_anomalies_events_event_id_ack_post: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **event_id** | **int**|  | 

### Return type

[**AnomalyEventRead**](AnomalyEventRead.md)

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

# **create_anomaly_rule_api_v1_anomalies_rules_post**
> AnomalyRuleRead create_anomaly_rule_api_v1_anomalies_rules_post(anomaly_rule_create_request)

Create Anomaly Rule

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.anomaly_rule_create_request import AnomalyRuleCreateRequest
from pulsegrid_sdk.models.anomaly_rule_read import AnomalyRuleRead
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
    api_instance = pulsegrid_sdk.AnomaliesApi(api_client)
    anomaly_rule_create_request = pulsegrid_sdk.AnomalyRuleCreateRequest() # AnomalyRuleCreateRequest | 

    try:
        # Create Anomaly Rule
        api_response = api_instance.create_anomaly_rule_api_v1_anomalies_rules_post(anomaly_rule_create_request)
        print("The response of AnomaliesApi->create_anomaly_rule_api_v1_anomalies_rules_post:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling AnomaliesApi->create_anomaly_rule_api_v1_anomalies_rules_post: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **anomaly_rule_create_request** | [**AnomalyRuleCreateRequest**](AnomalyRuleCreateRequest.md)|  | 

### Return type

[**AnomalyRuleRead**](AnomalyRuleRead.md)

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

# **delete_anomaly_rule_api_v1_anomalies_rules_rule_id_delete**
> delete_anomaly_rule_api_v1_anomalies_rules_rule_id_delete(rule_id)

Delete Anomaly Rule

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
    api_instance = pulsegrid_sdk.AnomaliesApi(api_client)
    rule_id = 56 # int | 

    try:
        # Delete Anomaly Rule
        api_instance.delete_anomaly_rule_api_v1_anomalies_rules_rule_id_delete(rule_id)
    except Exception as e:
        print("Exception when calling AnomaliesApi->delete_anomaly_rule_api_v1_anomalies_rules_rule_id_delete: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **rule_id** | **int**|  | 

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

# **evaluate_monitor_api_v1_anomalies_evaluate_monitor_id_post**
> AnomalyEvaluateResponse evaluate_monitor_api_v1_anomalies_evaluate_monitor_id_post(monitor_id, anomaly_evaluate_request=anomaly_evaluate_request)

Evaluate Monitor

Evaluate the monitor's active anomaly rules (or one explicit rule)
against the observed value and raise events for threshold breaches.

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.anomaly_evaluate_request import AnomalyEvaluateRequest
from pulsegrid_sdk.models.anomaly_evaluate_response import AnomalyEvaluateResponse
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
    api_instance = pulsegrid_sdk.AnomaliesApi(api_client)
    monitor_id = 56 # int | 
    anomaly_evaluate_request = pulsegrid_sdk.AnomalyEvaluateRequest() # AnomalyEvaluateRequest |  (optional)

    try:
        # Evaluate Monitor
        api_response = api_instance.evaluate_monitor_api_v1_anomalies_evaluate_monitor_id_post(monitor_id, anomaly_evaluate_request=anomaly_evaluate_request)
        print("The response of AnomaliesApi->evaluate_monitor_api_v1_anomalies_evaluate_monitor_id_post:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling AnomaliesApi->evaluate_monitor_api_v1_anomalies_evaluate_monitor_id_post: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **monitor_id** | **int**|  | 
 **anomaly_evaluate_request** | [**AnomalyEvaluateRequest**](AnomalyEvaluateRequest.md)|  | [optional] 

### Return type

[**AnomalyEvaluateResponse**](AnomalyEvaluateResponse.md)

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

# **get_anomaly_rule_api_v1_anomalies_rules_rule_id_get**
> AnomalyRuleRead get_anomaly_rule_api_v1_anomalies_rules_rule_id_get(rule_id)

Get Anomaly Rule

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.anomaly_rule_read import AnomalyRuleRead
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
    api_instance = pulsegrid_sdk.AnomaliesApi(api_client)
    rule_id = 56 # int | 

    try:
        # Get Anomaly Rule
        api_response = api_instance.get_anomaly_rule_api_v1_anomalies_rules_rule_id_get(rule_id)
        print("The response of AnomaliesApi->get_anomaly_rule_api_v1_anomalies_rules_rule_id_get:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling AnomaliesApi->get_anomaly_rule_api_v1_anomalies_rules_rule_id_get: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **rule_id** | **int**|  | 

### Return type

[**AnomalyRuleRead**](AnomalyRuleRead.md)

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

# **list_anomaly_events_api_v1_anomalies_events_get**
> AnomalyEventListResponse list_anomaly_events_api_v1_anomalies_events_get(status=status, monitor_id=monitor_id, limit=limit, offset=offset)

List Anomaly Events

Recent anomaly events for the org, newest first, with the true total.

Issue #235: ``limit`` / ``offset`` bound the page. ``AnomalyEvent`` rows
are append-only (every rule trip inserts a row) and nothing in
``backend/app`` prunes them, so an unbounded list made one GET cost the
org's entire anomaly history on each anomalies dashboard page load. The
bounds mirror ``GET /audit-logs`` and #217/#208's paged lists: same
parameter names, same default 50 and maximum 200, and the same
``detected_at`` desc + ``id`` desc ordering that ``offset`` pages through.

The default is 50 (not the tighter 20 used by ``list_workflow_runs``) to
match the established paged-list convention. Issue #363 reverses #235's
bare-list response shape — the same reversal #364 made for config
snapshots in #350 — because the anomalies dashboard derives its
open-events badge from the loaded page: any unacknowledged event older
than the newest 50 rows vanished from the badge count and the badge
showed a false all-clear. The envelope (``items`` / ``total`` / ``limit``
/ ``offset``, mirroring ``AuditLogListResponse``) lets the client report
the org's true open count and page past the first page; the bounding
itself is unchanged.

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.anomaly_event_list_response import AnomalyEventListResponse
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
    api_instance = pulsegrid_sdk.AnomaliesApi(api_client)
    status = 'status_example' # str |  (optional)
    monitor_id = 56 # int |  (optional)
    limit = 50 # int |  (optional) (default to 50)
    offset = 0 # int |  (optional) (default to 0)

    try:
        # List Anomaly Events
        api_response = api_instance.list_anomaly_events_api_v1_anomalies_events_get(status=status, monitor_id=monitor_id, limit=limit, offset=offset)
        print("The response of AnomaliesApi->list_anomaly_events_api_v1_anomalies_events_get:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling AnomaliesApi->list_anomaly_events_api_v1_anomalies_events_get: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **status** | **str**|  | [optional] 
 **monitor_id** | **int**|  | [optional] 
 **limit** | **int**|  | [optional] [default to 50]
 **offset** | **int**|  | [optional] [default to 0]

### Return type

[**AnomalyEventListResponse**](AnomalyEventListResponse.md)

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

# **list_anomaly_rules_api_v1_anomalies_rules_get**
> List[AnomalyRuleRead] list_anomaly_rules_api_v1_anomalies_rules_get()

List Anomaly Rules

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.anomaly_rule_read import AnomalyRuleRead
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
    api_instance = pulsegrid_sdk.AnomaliesApi(api_client)

    try:
        # List Anomaly Rules
        api_response = api_instance.list_anomaly_rules_api_v1_anomalies_rules_get()
        print("The response of AnomaliesApi->list_anomaly_rules_api_v1_anomalies_rules_get:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling AnomaliesApi->list_anomaly_rules_api_v1_anomalies_rules_get: %s\n" % e)
```



### Parameters

This endpoint does not need any parameter.

### Return type

[**List[AnomalyRuleRead]**](AnomalyRuleRead.md)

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

# **patch_anomaly_rule_api_v1_anomalies_rules_rule_id_patch**
> AnomalyRuleRead patch_anomaly_rule_api_v1_anomalies_rules_rule_id_patch(rule_id, anomaly_rule_patch_request)

Patch Anomaly Rule

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.anomaly_rule_patch_request import AnomalyRulePatchRequest
from pulsegrid_sdk.models.anomaly_rule_read import AnomalyRuleRead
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
    api_instance = pulsegrid_sdk.AnomaliesApi(api_client)
    rule_id = 56 # int | 
    anomaly_rule_patch_request = pulsegrid_sdk.AnomalyRulePatchRequest() # AnomalyRulePatchRequest | 

    try:
        # Patch Anomaly Rule
        api_response = api_instance.patch_anomaly_rule_api_v1_anomalies_rules_rule_id_patch(rule_id, anomaly_rule_patch_request)
        print("The response of AnomaliesApi->patch_anomaly_rule_api_v1_anomalies_rules_rule_id_patch:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling AnomaliesApi->patch_anomaly_rule_api_v1_anomalies_rules_rule_id_patch: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **rule_id** | **int**|  | 
 **anomaly_rule_patch_request** | [**AnomalyRulePatchRequest**](AnomalyRulePatchRequest.md)|  | 

### Return type

[**AnomalyRuleRead**](AnomalyRuleRead.md)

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

