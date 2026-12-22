# OnCallOverrideRead


## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**created_at** | **datetime** |  | 
**ends_at** | **datetime** |  | 
**id** | **int** |  | 
**reason** | **str** |  | 
**responder_email** | **str** |  | 
**responder_name** | **str** |  | 
**schedule_id** | **int** |  | 
**starts_at** | **datetime** |  | 

## Example

```python
from pulsegrid_sdk.models.on_call_override_read import OnCallOverrideRead

# TODO update the JSON string below
json = "{}"
# create an instance of OnCallOverrideRead from a JSON string
on_call_override_read_instance = OnCallOverrideRead.from_json(json)
# print the JSON string representation of the object
print(OnCallOverrideRead.to_json())

# convert the object into a dict
on_call_override_read_dict = on_call_override_read_instance.to_dict()
# create an instance of OnCallOverrideRead from a dict
on_call_override_read_from_dict = OnCallOverrideRead.from_dict(on_call_override_read_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


