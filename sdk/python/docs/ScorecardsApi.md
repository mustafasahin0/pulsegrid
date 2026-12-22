# pulsegrid_sdk.ScorecardsApi

All URIs are relative to *http://localhost*

Method | HTTP request | Description
------------- | ------------- | -------------
[**export_scorecards_csv_api_v1_scorecards_export_csv_get**](ScorecardsApi.md#export_scorecards_csv_api_v1_scorecards_export_csv_get) | **GET** /api/v1/scorecards/export.csv | Export Scorecards Csv
[**get_scorecards_api_v1_scorecards_get**](ScorecardsApi.md#get_scorecards_api_v1_scorecards_get) | **GET** /api/v1/scorecards | Get Scorecards


# **export_scorecards_csv_api_v1_scorecards_export_csv_get**
> object export_scorecards_csv_api_v1_scorecards_export_csv_get(weeks=weeks)

Export Scorecards Csv

The same scorecard data as a downloadable flat CSV.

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
    api_instance = pulsegrid_sdk.ScorecardsApi(api_client)
    weeks = 8 # int |  (optional) (default to 8)

    try:
        # Export Scorecards Csv
        api_response = api_instance.export_scorecards_csv_api_v1_scorecards_export_csv_get(weeks=weeks)
        print("The response of ScorecardsApi->export_scorecards_csv_api_v1_scorecards_export_csv_get:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling ScorecardsApi->export_scorecards_csv_api_v1_scorecards_export_csv_get: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **weeks** | **int**|  | [optional] [default to 8]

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

# **get_scorecards_api_v1_scorecards_get**
> ScorecardReport get_scorecards_api_v1_scorecards_get(weeks=weeks)

Get Scorecards

Weekly reliability scorecards per monitor group (+ Ungrouped row).

Readable by any member; see the module docstring for the scoring math.

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.scorecard_report import ScorecardReport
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
    api_instance = pulsegrid_sdk.ScorecardsApi(api_client)
    weeks = 8 # int |  (optional) (default to 8)

    try:
        # Get Scorecards
        api_response = api_instance.get_scorecards_api_v1_scorecards_get(weeks=weeks)
        print("The response of ScorecardsApi->get_scorecards_api_v1_scorecards_get:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling ScorecardsApi->get_scorecards_api_v1_scorecards_get: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **weeks** | **int**|  | [optional] [default to 8]

### Return type

[**ScorecardReport**](ScorecardReport.md)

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

