# SlaPolicyCreateRequest


## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**ack_target_minutes** | **int** |  | [optional] [default to 15]
**resolve_target_minutes** | **int** |  | [optional] [default to 120]
**severity** | **str** |  | 

## Example

```python
from pulsegrid_sdk.models.sla_policy_create_request import SlaPolicyCreateRequest

# TODO update the JSON string below
json = "{}"
# create an instance of SlaPolicyCreateRequest from a JSON string
sla_policy_create_request_instance = SlaPolicyCreateRequest.from_json(json)
# print the JSON string representation of the object
print(SlaPolicyCreateRequest.to_json())

# convert the object into a dict
sla_policy_create_request_dict = sla_policy_create_request_instance.to_dict()
# create an instance of SlaPolicyCreateRequest from a dict
sla_policy_create_request_from_dict = SlaPolicyCreateRequest.from_dict(sla_policy_create_request_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


