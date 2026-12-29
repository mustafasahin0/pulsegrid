# EscalationStepRow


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
from pulsegrid_sdk.models.escalation_step_row import EscalationStepRow

# TODO update the JSON string below
json = "{}"
# create an instance of EscalationStepRow from a JSON string
escalation_step_row_instance = EscalationStepRow.from_json(json)
# print the JSON string representation of the object
print(EscalationStepRow.to_json())

# convert the object into a dict
escalation_step_row_dict = escalation_step_row_instance.to_dict()
# create an instance of EscalationStepRow from a dict
escalation_step_row_from_dict = EscalationStepRow.from_dict(escalation_step_row_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


