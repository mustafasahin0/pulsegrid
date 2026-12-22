# ProbeAgentEnrollRequest

Enrollment exchange: the one-time token is the credential.

## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**agent_id** | **int** |  | 
**enrollment_token** | **str** |  | 

## Example

```python
from pulsegrid_sdk.models.probe_agent_enroll_request import ProbeAgentEnrollRequest

# TODO update the JSON string below
json = "{}"
# create an instance of ProbeAgentEnrollRequest from a JSON string
probe_agent_enroll_request_instance = ProbeAgentEnrollRequest.from_json(json)
# print the JSON string representation of the object
print(ProbeAgentEnrollRequest.to_json())

# convert the object into a dict
probe_agent_enroll_request_dict = probe_agent_enroll_request_instance.to_dict()
# create an instance of ProbeAgentEnrollRequest from a dict
probe_agent_enroll_request_from_dict = ProbeAgentEnrollRequest.from_dict(probe_agent_enroll_request_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


