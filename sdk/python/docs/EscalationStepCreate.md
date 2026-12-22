# EscalationStepCreate

One rung of a policy: notify *alert_channel_id* after *delay_minutes*.

## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**alert_channel_id** | **int** |  | 
**delay_minutes** | **int** |  | [optional] [default to 0]

## Example

```python
from pulsegrid_sdk.models.escalation_step_create import EscalationStepCreate

# TODO update the JSON string below
json = "{}"
# create an instance of EscalationStepCreate from a JSON string
escalation_step_create_instance = EscalationStepCreate.from_json(json)
# print the JSON string representation of the object
print(EscalationStepCreate.to_json())

# convert the object into a dict
escalation_step_create_dict = escalation_step_create_instance.to_dict()
# create an instance of EscalationStepCreate from a dict
escalation_step_create_from_dict = EscalationStepCreate.from_dict(escalation_step_create_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


