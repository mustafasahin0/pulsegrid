# SlaPolicyRead


## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**ack_target_minutes** | **int** |  | 
**created_at** | **datetime** |  | 
**id** | **int** |  | 
**org_id** | **int** |  | 
**resolve_target_minutes** | **int** |  | 
**severity** | **str** |  | 

## Example

```python
from pulsegrid_sdk.models.sla_policy_read import SlaPolicyRead

# TODO update the JSON string below
json = "{}"
# create an instance of SlaPolicyRead from a JSON string
sla_policy_read_instance = SlaPolicyRead.from_json(json)
# print the JSON string representation of the object
print(SlaPolicyRead.to_json())

# convert the object into a dict
sla_policy_read_dict = sla_policy_read_instance.to_dict()
# create an instance of SlaPolicyRead from a dict
sla_policy_read_from_dict = SlaPolicyRead.from_dict(sla_policy_read_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


