# EscalationStepRead


## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**alert_channel_id** | **int** |  | 
**delay_minutes** | **int** |  | 
**id** | **int** |  | 
**policy_id** | **int** |  | 
**step_order** | **int** |  | 

## Example

```python
from pulsegrid_sdk.models.escalation_step_read import EscalationStepRead

# TODO update the JSON string below
json = "{}"
# create an instance of EscalationStepRead from a JSON string
escalation_step_read_instance = EscalationStepRead.from_json(json)
# print the JSON string representation of the object
print(EscalationStepRead.to_json())

# convert the object into a dict
escalation_step_read_dict = escalation_step_read_instance.to_dict()
# create an instance of EscalationStepRead from a dict
escalation_step_read_from_dict = EscalationStepRead.from_dict(escalation_step_read_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


