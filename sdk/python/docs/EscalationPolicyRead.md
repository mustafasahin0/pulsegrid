# EscalationPolicyRead


## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**created_at** | **datetime** |  | 
**description** | **str** |  | 
**id** | **int** |  | 
**name** | **str** |  | 
**org_id** | **int** |  | 
**steps** | [**List[EscalationStepRead]**](EscalationStepRead.md) |  | [optional] [default to []]

## Example

```python
from pulsegrid_sdk.models.escalation_policy_read import EscalationPolicyRead

# TODO update the JSON string below
json = "{}"
# create an instance of EscalationPolicyRead from a JSON string
escalation_policy_read_instance = EscalationPolicyRead.from_json(json)
# print the JSON string representation of the object
print(EscalationPolicyRead.to_json())

# convert the object into a dict
escalation_policy_read_dict = escalation_policy_read_instance.to_dict()
# create an instance of EscalationPolicyRead from a dict
escalation_policy_read_from_dict = EscalationPolicyRead.from_dict(escalation_policy_read_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


