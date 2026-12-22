# AgentProposedActionRead

A proposal awaiting (or carrying) a human decision.  ``status`` is ``pending`` until an ``owner``/``admin`` decides, then ``approved`` (executed — ``execution_result`` and ``executed_resource_id`` record what happened) or ``rejected``. ``failed`` marks an approval whose execution raised, which is deliberately distinguishable from a decline.

## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**action_type** | **str** |  | 
**created_at** | **datetime** |  | 
**decided_at** | **datetime** |  | 
**decided_by_user_id** | **int** |  | 
**executed_resource_id** | **int** |  | 
**execution_result** | **str** |  | 
**id** | **int** |  | 
**investigation_id** | **int** |  | 
**org_id** | **int** |  | 
**payload** | **Dict[str, object]** |  | [optional] 
**rationale** | **str** |  | 
**status** | **str** |  | 
**title** | **str** |  | 

## Example

```python
from pulsegrid_sdk.models.agent_proposed_action_read import AgentProposedActionRead

# TODO update the JSON string below
json = "{}"
# create an instance of AgentProposedActionRead from a JSON string
agent_proposed_action_read_instance = AgentProposedActionRead.from_json(json)
# print the JSON string representation of the object
print(AgentProposedActionRead.to_json())

# convert the object into a dict
agent_proposed_action_read_dict = agent_proposed_action_read_instance.to_dict()
# create an instance of AgentProposedActionRead from a dict
agent_proposed_action_read_from_dict = AgentProposedActionRead.from_dict(agent_proposed_action_read_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


