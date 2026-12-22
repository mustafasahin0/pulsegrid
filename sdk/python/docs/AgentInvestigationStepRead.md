# AgentInvestigationStepRead

One tool step of an investigation trace.  ``evidence`` is the parsed, **already-redacted** ``evidence_json`` (the model's ``evidence`` property), so a member-facing read never has to re-scrub it. ``status`` is ``completed``, ``skipped`` (precondition absent — e.g. a heartbeat incident has no monitor to inspect) or ``failed`` (the tool raised; the run continued).

## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**created_at** | **datetime** |  | 
**duration_ms** | **int** |  | 
**evidence** | **Dict[str, object]** |  | [optional] 
**id** | **int** |  | 
**investigation_id** | **int** |  | 
**org_id** | **int** |  | 
**status** | **str** |  | 
**step_order** | **int** |  | 
**summary** | **str** |  | 
**tool_name** | **str** |  | 

## Example

```python
from pulsegrid_sdk.models.agent_investigation_step_read import AgentInvestigationStepRead

# TODO update the JSON string below
json = "{}"
# create an instance of AgentInvestigationStepRead from a JSON string
agent_investigation_step_read_instance = AgentInvestigationStepRead.from_json(json)
# print the JSON string representation of the object
print(AgentInvestigationStepRead.to_json())

# convert the object into a dict
agent_investigation_step_read_dict = agent_investigation_step_read_instance.to_dict()
# create an instance of AgentInvestigationStepRead from a dict
agent_investigation_step_read_from_dict = AgentInvestigationStepRead.from_dict(agent_investigation_step_read_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


