# pulsegrid_sdk.AgentTriageApi

All URIs are relative to *http://localhost*

Method | HTTP request | Description
------------- | ------------- | -------------
[**approve_agent_action_api_v1_agent_proposed_actions_action_id_approve_post**](AgentTriageApi.md#approve_agent_action_api_v1_agent_proposed_actions_action_id_approve_post) | **POST** /api/v1/agent-proposed-actions/{action_id}/approve | Approve Agent Action
[**get_investigation_api_v1_agent_investigations_investigation_id_get**](AgentTriageApi.md#get_investigation_api_v1_agent_investigations_investigation_id_get) | **GET** /api/v1/agent-investigations/{investigation_id} | Get Investigation
[**list_incident_investigations_api_v1_incidents_incident_id_investigations_get**](AgentTriageApi.md#list_incident_investigations_api_v1_incidents_incident_id_investigations_get) | **GET** /api/v1/incidents/{incident_id}/investigations | List Incident Investigations
[**list_investigations_api_v1_agent_investigations_get**](AgentTriageApi.md#list_investigations_api_v1_agent_investigations_get) | **GET** /api/v1/agent-investigations | List Investigations
[**reject_agent_action_api_v1_agent_proposed_actions_action_id_reject_post**](AgentTriageApi.md#reject_agent_action_api_v1_agent_proposed_actions_action_id_reject_post) | **POST** /api/v1/agent-proposed-actions/{action_id}/reject | Reject Agent Action
[**trigger_incident_investigation_api_v1_incidents_incident_id_investigations_post**](AgentTriageApi.md#trigger_incident_investigation_api_v1_incidents_incident_id_investigations_post) | **POST** /api/v1/incidents/{incident_id}/investigations | Trigger Incident Investigation


# **approve_agent_action_api_v1_agent_proposed_actions_action_id_approve_post**
> AgentProposedActionRead approve_agent_action_api_v1_agent_proposed_actions_action_id_approve_post(action_id)

Approve Agent Action

Approve one proposal and execute it.

Writer-only, and the only path in this module that mutates tenant data —
the agent proposes, a human disposes. The engine claims the proposal
atomically (``pending -> approved``) before running the executor, so two
writers approving at the same moment execute it once; the loser gets a
409. The audit row and the executed resource land in the same commit.

``reason``-style free text is not part of this request: an approval is
recorded by who did it and what ran.

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.agent_proposed_action_read import AgentProposedActionRead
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
    api_instance = pulsegrid_sdk.AgentTriageApi(api_client)
    action_id = 56 # int | 

    try:
        # Approve Agent Action
        api_response = api_instance.approve_agent_action_api_v1_agent_proposed_actions_action_id_approve_post(action_id)
        print("The response of AgentTriageApi->approve_agent_action_api_v1_agent_proposed_actions_action_id_approve_post:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling AgentTriageApi->approve_agent_action_api_v1_agent_proposed_actions_action_id_approve_post: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **action_id** | **int**|  | 

### Return type

[**AgentProposedActionRead**](AgentProposedActionRead.md)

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

# **get_investigation_api_v1_agent_investigations_investigation_id_get**
> AgentInvestigationDetailRead get_investigation_api_v1_agent_investigations_investigation_id_get(investigation_id)

Get Investigation

One run with its full tool trace and every proposal (any org member).

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.agent_investigation_detail_read import AgentInvestigationDetailRead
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
    api_instance = pulsegrid_sdk.AgentTriageApi(api_client)
    investigation_id = 56 # int | 

    try:
        # Get Investigation
        api_response = api_instance.get_investigation_api_v1_agent_investigations_investigation_id_get(investigation_id)
        print("The response of AgentTriageApi->get_investigation_api_v1_agent_investigations_investigation_id_get:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling AgentTriageApi->get_investigation_api_v1_agent_investigations_investigation_id_get: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **investigation_id** | **int**|  | 

### Return type

[**AgentInvestigationDetailRead**](AgentInvestigationDetailRead.md)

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

# **list_incident_investigations_api_v1_incidents_incident_id_investigations_get**
> AgentInvestigationListResponse list_incident_investigations_api_v1_incidents_incident_id_investigations_get(incident_id, limit=limit, offset=offset)

List Incident Investigations

Triage history for one incident, newest first (any org member).

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.agent_investigation_list_response import AgentInvestigationListResponse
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
    api_instance = pulsegrid_sdk.AgentTriageApi(api_client)
    incident_id = 56 # int | 
    limit = 20 # int |  (optional) (default to 20)
    offset = 0 # int |  (optional) (default to 0)

    try:
        # List Incident Investigations
        api_response = api_instance.list_incident_investigations_api_v1_incidents_incident_id_investigations_get(incident_id, limit=limit, offset=offset)
        print("The response of AgentTriageApi->list_incident_investigations_api_v1_incidents_incident_id_investigations_get:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling AgentTriageApi->list_incident_investigations_api_v1_incidents_incident_id_investigations_get: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **incident_id** | **int**|  | 
 **limit** | **int**|  | [optional] [default to 20]
 **offset** | **int**|  | [optional] [default to 0]

### Return type

[**AgentInvestigationListResponse**](AgentInvestigationListResponse.md)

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

# **list_investigations_api_v1_agent_investigations_get**
> AgentInvestigationListResponse list_investigations_api_v1_agent_investigations_get(incident_id=incident_id, status=status, limit=limit, offset=offset)

List Investigations

Org-wide triage history, newest first, with optional filters.

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.agent_investigation_list_response import AgentInvestigationListResponse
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
    api_instance = pulsegrid_sdk.AgentTriageApi(api_client)
    incident_id = 56 # int |  (optional)
    status = 'status_example' # str |  (optional)
    limit = 20 # int |  (optional) (default to 20)
    offset = 0 # int |  (optional) (default to 0)

    try:
        # List Investigations
        api_response = api_instance.list_investigations_api_v1_agent_investigations_get(incident_id=incident_id, status=status, limit=limit, offset=offset)
        print("The response of AgentTriageApi->list_investigations_api_v1_agent_investigations_get:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling AgentTriageApi->list_investigations_api_v1_agent_investigations_get: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **incident_id** | **int**|  | [optional] 
 **status** | **str**|  | [optional] 
 **limit** | **int**|  | [optional] [default to 20]
 **offset** | **int**|  | [optional] [default to 0]

### Return type

[**AgentInvestigationListResponse**](AgentInvestigationListResponse.md)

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

# **reject_agent_action_api_v1_agent_proposed_actions_action_id_reject_post**
> AgentProposedActionRead reject_agent_action_api_v1_agent_proposed_actions_action_id_reject_post(action_id, agent_proposed_action_reject_request=agent_proposed_action_reject_request)

Reject Agent Action

Decline one proposal without executing anything.

``body.reason`` is stored on the proposal row (``execution_result``),
not in the audit metadata: it is free text the decider typed and may
quote anything, while the audit row's job here is to record *who* declined
*what*. The rejection is claimed with the same atomic ``pending`` guard as
an approval, so a decision can never be recorded twice.

The body is optional: a reason is worth recording but must not be a
precondition for declining, so a bare ``POST`` (no body, or ``{}``) is a
valid decision rather than a 422.

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.agent_proposed_action_read import AgentProposedActionRead
from pulsegrid_sdk.models.agent_proposed_action_reject_request import AgentProposedActionRejectRequest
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
    api_instance = pulsegrid_sdk.AgentTriageApi(api_client)
    action_id = 56 # int | 
    agent_proposed_action_reject_request = pulsegrid_sdk.AgentProposedActionRejectRequest() # AgentProposedActionRejectRequest |  (optional)

    try:
        # Reject Agent Action
        api_response = api_instance.reject_agent_action_api_v1_agent_proposed_actions_action_id_reject_post(action_id, agent_proposed_action_reject_request=agent_proposed_action_reject_request)
        print("The response of AgentTriageApi->reject_agent_action_api_v1_agent_proposed_actions_action_id_reject_post:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling AgentTriageApi->reject_agent_action_api_v1_agent_proposed_actions_action_id_reject_post: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **action_id** | **int**|  | 
 **agent_proposed_action_reject_request** | [**AgentProposedActionRejectRequest**](AgentProposedActionRejectRequest.md)|  | [optional] 

### Return type

[**AgentProposedActionRead**](AgentProposedActionRead.md)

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

# **trigger_incident_investigation_api_v1_incidents_incident_id_investigations_post**
> AgentInvestigationDetailRead trigger_incident_investigation_api_v1_incidents_incident_id_investigations_post(incident_id)

Trigger Incident Investigation

Run the triage agent over one incident and return the full trace.

Writer-only: a run reads telemetry and *proposes* mutations, and the
proposal queue is something a read-only member should not be able to
fill. There is no de-duplication window — every call is a deliberate new
run, and re-running after new telemetry arrives is the intended way to
refresh a conclusion. The audit row records who triggered it and which
engine produced the summary; ``AGENT_LLM_API_KEY`` is a server-side
setting and never appears in a response, a trace, or an audit row.

### Example

* Api Key Authentication (APIKeyHeader):
* OAuth Authentication (OAuth2PasswordBearer):

```python
import pulsegrid_sdk
from pulsegrid_sdk.models.agent_investigation_detail_read import AgentInvestigationDetailRead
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
    api_instance = pulsegrid_sdk.AgentTriageApi(api_client)
    incident_id = 56 # int | 

    try:
        # Trigger Incident Investigation
        api_response = api_instance.trigger_incident_investigation_api_v1_incidents_incident_id_investigations_post(incident_id)
        print("The response of AgentTriageApi->trigger_incident_investigation_api_v1_incidents_incident_id_investigations_post:\n")
        pprint(api_response)
    except Exception as e:
        print("Exception when calling AgentTriageApi->trigger_incident_investigation_api_v1_incidents_incident_id_investigations_post: %s\n" % e)
```



### Parameters


Name | Type | Description  | Notes
------------- | ------------- | ------------- | -------------
 **incident_id** | **int**|  | 

### Return type

[**AgentInvestigationDetailRead**](AgentInvestigationDetailRead.md)

### Authorization

[APIKeyHeader](../README.md#APIKeyHeader), [OAuth2PasswordBearer](../README.md#OAuth2PasswordBearer)

### HTTP request headers

 - **Content-Type**: Not defined
 - **Accept**: application/json

### HTTP response details

| Status code | Description | Response headers |
|-------------|-------------|------------------|
**201** | Successful Response |  -  |
**422** | Validation Error |  -  |

[[Back to top]](#) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to Model list]](../README.md#documentation-for-models) [[Back to README]](../README.md)

