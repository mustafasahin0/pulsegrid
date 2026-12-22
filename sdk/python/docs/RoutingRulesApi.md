# pulsegrid_sdk.RoutingRulesApi

All URIs are relative to *http://localhost*

Method | HTTP request | Description
------------- | ------------- | -------------
[**create_routing_rule_api_v1_routing_rules_post**](RoutingRulesApi.md#create_routing_rule_api_v1_routing_rules_post) | **POST** /api/v1/routing-rules | Create Routing Rule
[**delete_routing_rule_api_v1_routing_rules_rule_id_delete**](RoutingRulesApi.md#delete_routing_rule_api_v1_routing_rules_rule_id_delete) | **DELETE** /api/v1/routing-rules/{rule_id} | Delete Routing Rule
[**get_routing_rule_api_v1_routing_rules_rule_id_get**](RoutingRulesApi.md#get_routing_rule_api_v1_routing_rules_rule_id_get) | **GET** /api/v1/routing-rules/{rule_id} | Get Routing Rule
[**list_routing_rules_api_v1_routing_rules_get**](RoutingRulesApi.md#list_routing_rules_api_v1_routing_rules_get) | **GET** /api/v1/routing-rules | List Routing Rules
[**simulate_routing_api_v1_routing_rules_simulate_post**](RoutingRulesApi.md#simulate_routing_api_v1_routing_rules_simulate_post) | **POST** /api/v1/routing-rules/simulate | Simulate Routing
[**update_routing_rule_api_v1_routing_rules_rule_id_patch**](RoutingRulesApi.md#update_routing_rule_api_v1_routing_rules_rule_id_patch) | **PATCH** /api/v1/routing-rules/{rule_id} | Update Routing Rule


# **create_routing_rule_api_v1_routing_rules_post**
> RoutingRuleRead create_routing_rule_api_v1_routing_rules_post(routing_rule_create_request)

Create Routing Rule

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.routing_rule_create_request import RoutingRuleCreateRequest
from pulsegrid_sdk.models.routing_rule_read import RoutingRuleRead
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
    api_instance = pulsegrid_sdk.RoutingRulesApi(api_client)
    routing_rule_create_request = pulsegrid_sdk.RoutingRuleCreateRequest() # RoutingRuleCreateRequest | 

    try:
        # Create Routing Rule
        api_response = api_instance.create_routing_rule_api_v1_routing_rules_post(routing_rule_create_request)
        print("The response of RoutingRulesApi->create_routing_rule_api_v1_routing_rules_post:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling RoutingRulesApi->create_routing_rule_api_v1_routing_rules_post: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **routing_rule_create_request** | [**RoutingRuleCreateRequest**](RoutingRuleCreateRequest.md)|  | 

### Return type

[**RoutingRuleRead**](RoutingRuleRead.md)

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

# **delete_routing_rule_api_v1_routing_rules_rule_id_delete**
> delete_routing_rule_api_v1_routing_rules_rule_id_delete(rule_id)

Delete Routing Rule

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
    api_instance = pulsegrid_sdk.RoutingRulesApi(api_client)
    rule_id = 56 # int | 

    try:
        # Delete Routing Rule
        api_instance.delete_routing_rule_api_v1_routing_rules_rule_id_delete(rule_id)
    except Exception as e:
        print("Exception when calling RoutingRulesApi->delete_routing_rule_api_v1_routing_rules_rule_id_delete: %s\n" % e)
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

# **get_routing_rule_api_v1_routing_rules_rule_id_get**
> RoutingRuleRead get_routing_rule_api_v1_routing_rules_rule_id_get(rule_id)

Get Routing Rule

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.routing_rule_read import RoutingRuleRead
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
    api_instance = pulsegrid_sdk.RoutingRulesApi(api_client)
    rule_id = 56 # int | 

    try:
        # Get Routing Rule
        api_response = api_instance.get_routing_rule_api_v1_routing_rules_rule_id_get(rule_id)
        print("The response of RoutingRulesApi->get_routing_rule_api_v1_routing_rules_rule_id_get:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling RoutingRulesApi->get_routing_rule_api_v1_routing_rules_rule_id_get: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **rule_id** | **int**|  | 

### Return type

[**RoutingRuleRead**](RoutingRuleRead.md)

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

# **list_routing_rules_api_v1_routing_rules_get**
> List[RoutingRuleRead] list_routing_rules_api_v1_routing_rules_get()

List Routing Rules

The routing table — active and inactive, priority ascending.

Issue #87: member-facing read — ``target_config`` credential values
are masked for everyone but a human writer role that configures them.

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.routing_rule_read import RoutingRuleRead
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
    api_instance = pulsegrid_sdk.RoutingRulesApi(api_client)

    try:
        # List Routing Rules
        api_response = api_instance.list_routing_rules_api_v1_routing_rules_get()
        print("The response of RoutingRulesApi->list_routing_rules_api_v1_routing_rules_get:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling RoutingRulesApi->list_routing_rules_api_v1_routing_rules_get: %s\n" % e)
```



### Parameters

This endpoint does not need any parameter.

### Return type

[**List[RoutingRuleRead]**](RoutingRuleRead.md)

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

# **simulate_routing_api_v1_routing_rules_simulate_post**
> List[RoutingRuleRead] simulate_routing_api_v1_routing_rules_simulate_post(route_simulate_request)

Simulate Routing

Return the rules that would fire for a candidate alert payload.

Active rules only, priority ascending (ties on id) — the order a real
dispatch would walk them. An empty payload (no severity, no tags)
matches exactly the rules whose filters are all unset.

Issue #87: the simulation serializes the same member-facing read
schema, so ``target_config`` credential values are masked under the
same rule as the list/get endpoints.

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.route_simulate_request import RouteSimulateRequest
from pulsegrid_sdk.models.routing_rule_read import RoutingRuleRead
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
    api_instance = pulsegrid_sdk.RoutingRulesApi(api_client)
    route_simulate_request = pulsegrid_sdk.RouteSimulateRequest() # RouteSimulateRequest | 

    try:
        # Simulate Routing
        api_response = api_instance.simulate_routing_api_v1_routing_rules_simulate_post(route_simulate_request)
        print("The response of RoutingRulesApi->simulate_routing_api_v1_routing_rules_simulate_post:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling RoutingRulesApi->simulate_routing_api_v1_routing_rules_simulate_post: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **route_simulate_request** | [**RouteSimulateRequest**](RouteSimulateRequest.md)|  | 

### Return type

[**List[RoutingRuleRead]**](RoutingRuleRead.md)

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

# **update_routing_rule_api_v1_routing_rules_rule_id_patch**
> RoutingRuleRead update_routing_rule_api_v1_routing_rules_rule_id_patch(rule_id, routing_rule_patch_request)

Update Routing Rule

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.routing_rule_patch_request import RoutingRulePatchRequest
from pulsegrid_sdk.models.routing_rule_read import RoutingRuleRead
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
    api_instance = pulsegrid_sdk.RoutingRulesApi(api_client)
    rule_id = 56 # int | 
    routing_rule_patch_request = pulsegrid_sdk.RoutingRulePatchRequest() # RoutingRulePatchRequest | 

    try:
        # Update Routing Rule
        api_response = api_instance.update_routing_rule_api_v1_routing_rules_rule_id_patch(rule_id, routing_rule_patch_request)
        print("The response of RoutingRulesApi->update_routing_rule_api_v1_routing_rules_rule_id_patch:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling RoutingRulesApi->update_routing_rule_api_v1_routing_rules_rule_id_patch: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **rule_id** | **int**|  | 
 **routing_rule_patch_request** | [**RoutingRulePatchRequest**](RoutingRulePatchRequest.md)|  | 

### Return type

[**RoutingRuleRead**](RoutingRuleRead.md)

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

