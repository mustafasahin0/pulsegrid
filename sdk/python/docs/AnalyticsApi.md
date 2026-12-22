# pulsegrid_sdk.AnalyticsApi

All URIs are relative to *http://localhost*

Method | HTTP request | Description
------------- | ------------- | -------------
[**alert_fatigue_api_v1_analytics_alert_fatigue_get**](AnalyticsApi.md#alert_fatigue_api_v1_analytics_alert_fatigue_get) | **GET** /api/v1/analytics/alert-fatigue | Alert Fatigue
[**dead_letter_deliveries_api_v1_analytics_deliveries_dead_letter_get**](AnalyticsApi.md#dead_letter_deliveries_api_v1_analytics_deliveries_dead_letter_get) | **GET** /api/v1/analytics/deliveries/dead-letter | Dead Letter Deliveries
[**delivery_health_api_v1_analytics_delivery_health_get**](AnalyticsApi.md#delivery_health_api_v1_analytics_delivery_health_get) | **GET** /api/v1/analytics/delivery-health | Delivery Health
[**export_alert_fatigue_csv_api_v1_analytics_alert_fatigue_export_csv_get**](AnalyticsApi.md#export_alert_fatigue_csv_api_v1_analytics_alert_fatigue_export_csv_get) | **GET** /api/v1/analytics/alert-fatigue/export.csv | Export Alert Fatigue Csv
[**export_delivery_health_csv_api_v1_analytics_delivery_health_export_csv_get**](AnalyticsApi.md#export_delivery_health_csv_api_v1_analytics_delivery_health_export_csv_get) | **GET** /api/v1/analytics/delivery-health/export.csv | Export Delivery Health Csv


# **alert_fatigue_api_v1_analytics_alert_fatigue_get**
> AlertFatigueReport alert_fatigue_api_v1_analytics_alert_fatigue_get(days=days)

Alert Fatigue

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.alert_fatigue_report import AlertFatigueReport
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
    api_instance = pulsegrid_sdk.AnalyticsApi(api_client)
    days = 30 # int |  (optional) (default to 30)

    try:
        # Alert Fatigue
        api_response = api_instance.alert_fatigue_api_v1_analytics_alert_fatigue_get(days=days)
        print("The response of AnalyticsApi->alert_fatigue_api_v1_analytics_alert_fatigue_get:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling AnalyticsApi->alert_fatigue_api_v1_analytics_alert_fatigue_get: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **days** | **int**|  | [optional] [default to 30]

### Return type

[**AlertFatigueReport**](AlertFatigueReport.md)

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

# **dead_letter_deliveries_api_v1_analytics_deliveries_dead_letter_get**
> List[DeadLetterItem] dead_letter_deliveries_api_v1_analytics_deliveries_dead_letter_get(limit=limit)

Dead Letter Deliveries

Unified dead-letter queue, newest first (V14.4).

Latest terminal attempt per logical webhook/notification delivery
plus failed subscriber-webhook rows, each tagged with ``source``
and the ids the V14.1/V14.2 replay endpoints need.

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.dead_letter_item import DeadLetterItem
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
    api_instance = pulsegrid_sdk.AnalyticsApi(api_client)
    limit = 50 # int |  (optional) (default to 50)

    try:
        # Dead Letter Deliveries
        api_response = api_instance.dead_letter_deliveries_api_v1_analytics_deliveries_dead_letter_get(limit=limit)
        print("The response of AnalyticsApi->dead_letter_deliveries_api_v1_analytics_deliveries_dead_letter_get:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling AnalyticsApi->dead_letter_deliveries_api_v1_analytics_deliveries_dead_letter_get: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **limit** | **int**|  | [optional] [default to 50]

### Return type

[**List[DeadLetterItem]**](DeadLetterItem.md)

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

# **delivery_health_api_v1_analytics_delivery_health_get**
> DeliveryHealthReport delivery_health_api_v1_analytics_delivery_health_get(days=days)

Delivery Health

Logical-delivery health per target over the trailing window (V14.4).

Readable by any member; see ``DeliveryHealthReport`` for the
counting rule.

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.delivery_health_report import DeliveryHealthReport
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
    api_instance = pulsegrid_sdk.AnalyticsApi(api_client)
    days = 30 # int |  (optional) (default to 30)

    try:
        # Delivery Health
        api_response = api_instance.delivery_health_api_v1_analytics_delivery_health_get(days=days)
        print("The response of AnalyticsApi->delivery_health_api_v1_analytics_delivery_health_get:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling AnalyticsApi->delivery_health_api_v1_analytics_delivery_health_get: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **days** | **int**|  | [optional] [default to 30]

### Return type

[**DeliveryHealthReport**](DeliveryHealthReport.md)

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

# **export_alert_fatigue_csv_api_v1_analytics_alert_fatigue_export_csv_get**
> object export_alert_fatigue_csv_api_v1_analytics_alert_fatigue_export_csv_get(days=days)

Export Alert Fatigue Csv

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
    api_instance = pulsegrid_sdk.AnalyticsApi(api_client)
    days = 30 # int |  (optional) (default to 30)

    try:
        # Export Alert Fatigue Csv
        api_response = api_instance.export_alert_fatigue_csv_api_v1_analytics_alert_fatigue_export_csv_get(days=days)
        print("The response of AnalyticsApi->export_alert_fatigue_csv_api_v1_analytics_alert_fatigue_export_csv_get:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling AnalyticsApi->export_alert_fatigue_csv_api_v1_analytics_alert_fatigue_export_csv_get: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **days** | **int**|  | [optional] [default to 30]

### Return type

**object**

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

# **export_delivery_health_csv_api_v1_analytics_delivery_health_export_csv_get**
> object export_delivery_health_csv_api_v1_analytics_delivery_health_export_csv_get(days=days)

Export Delivery Health Csv

The same delivery-health data as a downloadable flat CSV.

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
    api_instance = pulsegrid_sdk.AnalyticsApi(api_client)
    days = 30 # int |  (optional) (default to 30)

    try:
        # Export Delivery Health Csv
        api_response = api_instance.export_delivery_health_csv_api_v1_analytics_delivery_health_export_csv_get(days=days)
        print("The response of AnalyticsApi->export_delivery_health_csv_api_v1_analytics_delivery_health_export_csv_get:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling AnalyticsApi->export_delivery_health_csv_api_v1_analytics_delivery_health_export_csv_get: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **days** | **int**|  | [optional] [default to 30]

### Return type

**object**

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

