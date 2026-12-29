# EscalationPolicyRow


## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**created_at** | **datetime** |  | 
**description** | **str** |  | [optional] 
**id** | **int** |  | 
**name** | **str** |  | 
**org_id** | **int** |  | 

## Example

```python
from pulsegrid_sdk.models.escalation_policy_row import EscalationPolicyRow

# TODO update the JSON string below
json = "{}"
# create an instance of EscalationPolicyRow from a JSON string
escalation_policy_row_instance = EscalationPolicyRow.from_json(json)
# print the JSON string representation of the object
print(EscalationPolicyRow.to_json())

# convert the object into a dict
escalation_policy_row_dict = escalation_policy_row_instance.to_dict()
# create an instance of EscalationPolicyRow from a dict
escalation_policy_row_from_dict = EscalationPolicyRow.from_dict(escalation_policy_row_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


