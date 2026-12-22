# EscalationPolicyCreateRequest


## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**description** | **str** |  | [optional] 
**name** | **str** |  | 
**steps** | [**List[EscalationStepCreate]**](EscalationStepCreate.md) |  | 

## Example

```python
from pulsegrid_sdk.models.escalation_policy_create_request import EscalationPolicyCreateRequest

# TODO update the JSON string below
json = "{}"
# create an instance of EscalationPolicyCreateRequest from a JSON string
escalation_policy_create_request_instance = EscalationPolicyCreateRequest.from_json(json)
# print the JSON string representation of the object
print(EscalationPolicyCreateRequest.to_json())

# convert the object into a dict
escalation_policy_create_request_dict = escalation_policy_create_request_instance.to_dict()
# create an instance of EscalationPolicyCreateRequest from a dict
escalation_policy_create_request_from_dict = EscalationPolicyCreateRequest.from_dict(escalation_policy_create_request_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


