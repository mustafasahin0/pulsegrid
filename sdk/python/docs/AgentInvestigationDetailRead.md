# AgentInvestigationDetailRead

Detail form: the same row plus the full trace and every proposal.

## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**completed_at** | **datetime** |  | 
**confidence_score** | **int** |  | 
**created_at** | **datetime** |  | 
**fallback_reason** | **str** |  | 
**id** | **int** |  | 
**incident_id** | **int** |  | 
**incident_title** | **str** |  | [optional] 
**model_name** | **str** |  | 
**org_id** | **int** |  | 
**pending_action_count** | **int** |  | [optional] [default to 0]
**proposed_actions** | [**List[AgentProposedActionRead]**](AgentProposedActionRead.md) |  | [optional] 
**provider** | **str** |  | 
**root_cause_hypothesis** | **str** |  | 
**started_at** | **datetime** |  | 
**status** | **str** |  | 
**step_count** | **int** |  | [optional] [default to 0]
**steps** | [**List[AgentInvestigationStepRead]**](AgentInvestigationStepRead.md) |  | [optional] 
**summary** | **str** |  | 
**triggered_by_user_id** | **int** |  | 

## Example

```python
from pulsegrid_sdk.models.agent_investigation_detail_read import AgentInvestigationDetailRead

# TODO update the JSON string below
json = "{}"
# create an instance of AgentInvestigationDetailRead from a JSON string
agent_investigation_detail_read_instance = AgentInvestigationDetailRead.from_json(json)
# print the JSON string representation of the object
print(AgentInvestigationDetailRead.to_json())

# convert the object into a dict
agent_investigation_detail_read_dict = agent_investigation_detail_read_instance.to_dict()
# create an instance of AgentInvestigationDetailRead from a dict
agent_investigation_detail_read_from_dict = AgentInvestigationDetailRead.from_dict(agent_investigation_detail_read_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


