# ProbeAgentCreateRequest


## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**auth_mode** | **str** |  | [optional] [default to 'legacy']
**name** | **str** |  | 

## Example

```python
from pulsegrid_sdk.models.probe_agent_create_request import ProbeAgentCreateRequest

# TODO update the JSON string below
json = "{}"
# create an instance of ProbeAgentCreateRequest from a JSON string
probe_agent_create_request_instance = ProbeAgentCreateRequest.from_json(json)
# print the JSON string representation of the object
print(ProbeAgentCreateRequest.to_json())

# convert the object into a dict
probe_agent_create_request_dict = probe_agent_create_request_instance.to_dict()
# create an instance of ProbeAgentCreateRequest from a dict
probe_agent_create_request_from_dict = ProbeAgentCreateRequest.from_dict(probe_agent_create_request_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


