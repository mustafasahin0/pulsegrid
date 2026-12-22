# pulsegrid_sdk.IncidentClustersApi

All URIs are relative to *http://localhost*

Method | HTTP request | Description
------------- | ------------- | -------------
[**get_incident_cluster_api_v1_incident_clusters_cluster_id_get**](IncidentClustersApi.md#get_incident_cluster_api_v1_incident_clusters_cluster_id_get) | **GET** /api/v1/incident-clusters/{cluster_id} | Get Incident Cluster
[**list_incident_clusters_api_v1_incident_clusters_get**](IncidentClustersApi.md#list_incident_clusters_api_v1_incident_clusters_get) | **GET** /api/v1/incident-clusters | List Incident Clusters


# **get_incident_cluster_api_v1_incident_clusters_cluster_id_get**
> IncidentClusterRead get_incident_cluster_api_v1_incident_clusters_cluster_id_get(cluster_id)

Get Incident Cluster

One recurring-incident pattern (404 across orgs, V11.2).

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.incident_cluster_read import IncidentClusterRead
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
    api_instance = pulsegrid_sdk.IncidentClustersApi(api_client)
    cluster_id = 56 # int | 

    try:
        # Get Incident Cluster
        api_response = api_instance.get_incident_cluster_api_v1_incident_clusters_cluster_id_get(cluster_id)
        print("The response of IncidentClustersApi->get_incident_cluster_api_v1_incident_clusters_cluster_id_get:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling IncidentClustersApi->get_incident_cluster_api_v1_incident_clusters_cluster_id_get: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **cluster_id** | **int**|  | 

### Return type

[**IncidentClusterRead**](IncidentClusterRead.md)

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

# **list_incident_clusters_api_v1_incident_clusters_get**
> List[IncidentClusterRead] list_incident_clusters_api_v1_incident_clusters_get(days=days)

List Incident Clusters

Recurring-incident patterns, most-recurring first (V11.2).

``days`` bounds how far back ``last_seen`` may fall — a pattern
whose latest occurrence is older than the window drops out.

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.incident_cluster_read import IncidentClusterRead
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
    api_instance = pulsegrid_sdk.IncidentClustersApi(api_client)
    days = 90 # int |  (optional) (default to 90)

    try:
        # List Incident Clusters
        api_response = api_instance.list_incident_clusters_api_v1_incident_clusters_get(days=days)
        print("The response of IncidentClustersApi->list_incident_clusters_api_v1_incident_clusters_get:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling IncidentClustersApi->list_incident_clusters_api_v1_incident_clusters_get: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **days** | **int**|  | [optional] [default to 90]

### Return type

[**List[IncidentClusterRead]**](IncidentClusterRead.md)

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

