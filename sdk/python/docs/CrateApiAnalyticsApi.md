# pulsegrid_sdk.CrateApiAnalyticsApi

All URIs are relative to *http://localhost*

Method | HTTP request | Description
------------- | ------------- | -------------
[**analytics_alert_fatigue**](CrateApiAnalyticsApi.md#analytics_alert_fatigue) | **GET** /api/v1/analytics/alert-fatigue | 
[**analytics_dead_letter_deliveries**](CrateApiAnalyticsApi.md#analytics_dead_letter_deliveries) | **GET** /api/v1/analytics/deliveries/dead-letter | 
[**analytics_delivery_health**](CrateApiAnalyticsApi.md#analytics_delivery_health) | **GET** /api/v1/analytics/delivery-health | 
[**analytics_export_alert_fatigue_csv**](CrateApiAnalyticsApi.md#analytics_export_alert_fatigue_csv) | **GET** /api/v1/analytics/alert-fatigue/export.csv | 
[**analytics_export_delivery_health_csv**](CrateApiAnalyticsApi.md#analytics_export_delivery_health_csv) | **GET** /api/v1/analytics/delivery-health/export.csv | 


# **analytics_alert_fatigue**
> AlertFatigueReport analytics_alert_fatigue(days=days)

### Example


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


# Enter a context with an instance of the API client
with pulsegrid_sdk.ApiClient(configuration) as api_client:
    # Create an instance of the API class
    api_instance = pulsegrid_sdk.CrateApiAnalyticsApi(api_client)
    days = 56 # int | Trailing window in days (1-365, default 30) (optional)

    try:
        api_response = api_instance.analytics_alert_fatigue(days=days)
        print("The response of CrateApiAnalyticsApi->analytics_alert_fatigue:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling CrateApiAnalyticsApi->analytics_alert_fatigue: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **days** | **int**| Trailing window in days (1-365, default 30) | [optional] 

### Return type

[**AlertFatigueReport**](AlertFatigueReport.md)

### Authorization

No authorization required

### HTTP request headers

 - **Content-Type**: Not defined
 - **Accept**: application/json

### HTTP response details

| Status code | Description | Response headers |
|-------------|-------------|------------------|
**200** | Alert-fatigue report |  -  |
**401** | Unauthorized |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to Model list]](../README.md#documentation-for-models) [[Back to README]](../README.md)

# **analytics_dead_letter_deliveries**
> List[DeadLetterItem] analytics_dead_letter_deliveries(limit=limit)

### Example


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


# Enter a context with an instance of the API client
with pulsegrid_sdk.ApiClient(configuration) as api_client:
    # Create an instance of the API class
    api_instance = pulsegrid_sdk.CrateApiAnalyticsApi(api_client)
    limit = 56 # int | Max items (1-200, default 50) (optional)

    try:
        api_response = api_instance.analytics_dead_letter_deliveries(limit=limit)
        print("The response of CrateApiAnalyticsApi->analytics_dead_letter_deliveries:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling CrateApiAnalyticsApi->analytics_dead_letter_deliveries: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **limit** | **int**| Max items (1-200, default 50) | [optional] 

### Return type

[**List[DeadLetterItem]**](DeadLetterItem.md)

### Authorization

No authorization required

### HTTP request headers

 - **Content-Type**: Not defined
 - **Accept**: application/json

### HTTP response details

| Status code | Description | Response headers |
|-------------|-------------|------------------|
**200** | Dead-letter queue, newest first |  -  |
**401** | Unauthorized |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to Model list]](../README.md#documentation-for-models) [[Back to README]](../README.md)

# **analytics_delivery_health**
> DeliveryHealthReport analytics_delivery_health(days=days)

### Example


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


# Enter a context with an instance of the API client
with pulsegrid_sdk.ApiClient(configuration) as api_client:
    # Create an instance of the API class
    api_instance = pulsegrid_sdk.CrateApiAnalyticsApi(api_client)
    days = 56 # int | Trailing window in days (1-365, default 30) (optional)

    try:
        api_response = api_instance.analytics_delivery_health(days=days)
        print("The response of CrateApiAnalyticsApi->analytics_delivery_health:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling CrateApiAnalyticsApi->analytics_delivery_health: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **days** | **int**| Trailing window in days (1-365, default 30) | [optional] 

### Return type

[**DeliveryHealthReport**](DeliveryHealthReport.md)

### Authorization

No authorization required

### HTTP request headers

 - **Content-Type**: Not defined
 - **Accept**: application/json

### HTTP response details

| Status code | Description | Response headers |
|-------------|-------------|------------------|
**200** | Delivery-health report |  -  |
**401** | Unauthorized |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to Model list]](../README.md#documentation-for-models) [[Back to README]](../README.md)

# **analytics_export_alert_fatigue_csv**
> analytics_export_alert_fatigue_csv(days=days)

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
    api_instance = pulsegrid_sdk.CrateApiAnalyticsApi(api_client)
    days = 56 # int | Trailing window in days (1-365, default 30) (optional)

    try:
        api_instance.analytics_export_alert_fatigue_csv(days=days)
    except Exception as e:
        print("Exception when calling CrateApiAnalyticsApi->analytics_export_alert_fatigue_csv: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **days** | **int**| Trailing window in days (1-365, default 30) | [optional] 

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
**200** | Alert-fatigue CSV export |  -  |
**401** | Unauthorized |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to Model list]](../README.md#documentation-for-models) [[Back to README]](../README.md)

# **analytics_export_delivery_health_csv**
> analytics_export_delivery_health_csv(days=days)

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
    api_instance = pulsegrid_sdk.CrateApiAnalyticsApi(api_client)
    days = 56 # int | Trailing window in days (1-365, default 30) (optional)

    try:
        api_instance.analytics_export_delivery_health_csv(days=days)
    except Exception as e:
        print("Exception when calling CrateApiAnalyticsApi->analytics_export_delivery_health_csv: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **days** | **int**| Trailing window in days (1-365, default 30) | [optional] 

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
**200** | Delivery-health CSV export |  -  |
**401** | Unauthorized |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to Model list]](../README.md#documentation-for-models) [[Back to README]](../README.md)

