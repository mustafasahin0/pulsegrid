# AgentInvestigationRead

One triage run, list form.  ``provider`` is ``deterministic`` when the heuristic engine produced the synthesis and ``llm`` when a configured endpoint did; ``fallback_reason`` is a sanitized explanation of why an ``llm`` run degraded to the heuristic engine (never the key, never a raw exception string). ``step_count`` / ``pending_action_count`` let a list render without fetching the trace; the detail endpoint carries the rows themselves.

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
**provider** | **str** |  | 
**root_cause_hypothesis** | **str** |  | 
**started_at** | **datetime** |  | 
**status** | **str** |  | 
**step_count** | **int** |  | [optional] [default to 0]
**summary** | **str** |  | 
**triggered_by_user_id** | **int** |  | 

## Example

```python
from pulsegrid_sdk.models.agent_investigation_read import AgentInvestigationRead

# TODO update the JSON string below
json = "{}"
# create an instance of AgentInvestigationRead from a JSON string
agent_investigation_read_instance = AgentInvestigationRead.from_json(json)
# print the JSON string representation of the object
print(AgentInvestigationRead.to_json())

# convert the object into a dict
agent_investigation_read_dict = agent_investigation_read_instance.to_dict()
# create an instance of AgentInvestigationRead from a dict
agent_investigation_read_from_dict = AgentInvestigationRead.from_dict(agent_investigation_read_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


