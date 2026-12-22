# AgentProposedActionRejectRequest

``POST /agent-proposed-actions/{action_id}/reject`` body.  ``reason`` is optional free text the decider supplies for the audit log and for the next reader of this trace. Length-capped like every other user-authored note field; it is stored verbatim and never interpreted.

## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**reason** | **str** |  | [optional] 

## Example

```python
from pulsegrid_sdk.models.agent_proposed_action_reject_request import AgentProposedActionRejectRequest

# TODO update the JSON string below
json = "{}"
# create an instance of AgentProposedActionRejectRequest from a JSON string
agent_proposed_action_reject_request_instance = AgentProposedActionRejectRequest.from_json(json)
# print the JSON string representation of the object
print(AgentProposedActionRejectRequest.to_json())

# convert the object into a dict
agent_proposed_action_reject_request_dict = agent_proposed_action_reject_request_instance.to_dict()
# create an instance of AgentProposedActionRejectRequest from a dict
agent_proposed_action_reject_request_from_dict = AgentProposedActionRejectRequest.from_dict(agent_proposed_action_reject_request_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


