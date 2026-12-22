# AgentInvestigationListResponse

Paginated investigation history — mirrors ``AuditLogListResponse``.

## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**items** | [**List[AgentInvestigationRead]**](AgentInvestigationRead.md) |  | 
**limit** | **int** |  | 
**offset** | **int** |  | 
**total** | **int** |  | 

## Example

```python
from pulsegrid_sdk.models.agent_investigation_list_response import AgentInvestigationListResponse

# TODO update the JSON string below
json = "{}"
# create an instance of AgentInvestigationListResponse from a JSON string
agent_investigation_list_response_instance = AgentInvestigationListResponse.from_json(json)
# print the JSON string representation of the object
print(AgentInvestigationListResponse.to_json())

# convert the object into a dict
agent_investigation_list_response_dict = agent_investigation_list_response_instance.to_dict()
# create an instance of AgentInvestigationListResponse from a dict
agent_investigation_list_response_from_dict = AgentInvestigationListResponse.from_dict(agent_investigation_list_response_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


