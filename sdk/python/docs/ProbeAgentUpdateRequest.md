# ProbeAgentUpdateRequest

Partial update — only the provided fields change.  ``name`` is a NOT NULL column and ``is_active`` is a defaulted NOT NULL column, so an explicit ``null`` on either is a client error and is rejected here (issue #156: the null used to fall through the handler's ``is not None`` guards to a misleading 200 no-op that still wrote an update audit row). Omitting a field remains the no-op path.

## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**is_active** | **bool** |  | [optional] 
**name** | **str** |  | [optional] 

## Example

```python
from pulsegrid_sdk.models.probe_agent_update_request import ProbeAgentUpdateRequest

# TODO update the JSON string below
json = "{}"
# create an instance of ProbeAgentUpdateRequest from a JSON string
probe_agent_update_request_instance = ProbeAgentUpdateRequest.from_json(json)
# print the JSON string representation of the object
print(ProbeAgentUpdateRequest.to_json())

# convert the object into a dict
probe_agent_update_request_dict = probe_agent_update_request_instance.to_dict()
# create an instance of ProbeAgentUpdateRequest from a dict
probe_agent_update_request_from_dict = ProbeAgentUpdateRequest.from_dict(probe_agent_update_request_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


